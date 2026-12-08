> **Français** · [English](QUALITY_REPORTS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Rapports de qualité (sur opt-in)

Un fabricant d’appareils veut savoir, avant que les clients ne se plaignent, que le firmware 1.5.0 a fait rater une commande sur quatre à la lampe.
OpenBridge vérifie déjà chaque action en relisant l’état de l’appareil, donc il le sait. Avec le consentement du propriétaire, il peut
compter ces événements, et le propriétaire peut choisir de partager les comptes.

## Pour les propriétaires

```
openbridge quality enable --consent ALLOW     # off until you do this
openbridge quality report --markdown nov.md   # what your devices did this month
openbridge quality export --month 2026-11 --out openbridge-quality-2026-11.json
openbridge quality disable --forget           # stop and erase everything counted
```

Ce qui est compté, par mois et par (fabricant, modèle, firmware, catégorie, action) : exécutions, vérifiées, non vérifiées,
échouées, bloquées par la politique, et un histogramme de latence (compartiments de 0,25 s à 32 s). Le fabricant, le modèle et le firmware viennent
du registre d’appareils de Home Assistant.

Ce qui n’est jamais conservé : noms d’appareils, pièces, identifiants d’entité, valeurs, heures exactes, adresses IP, identifiant d’installation. Le fichier d’export
est du JSON simple : lisez-le avant de l’envoyer. **Rien n’est jamais envoyé par OpenBridge** : partager le fichier est votre choix,
par e-mail ou par tout autre canal.

## Pour les fabricants d’appareils

Fusionnez les fichiers que les propriétaires vous envoient :

```
openbridge quality merge exports/*.json --markdown acme-2026-11.md
```

Le rapport donne, par modèle, firmware et action : exécutions, taux de réussite (vérifiées / (exécutions - bloquées)), latence p95 et le
nombre de foyers. Il signale les **régressions de firmware** : en comparant chaque firmware avec le précédent du même modèle,

- le taux de réussite a baissé de 10 points ou plus (chaque version avec au moins 20 exécutions), ou
- la latence p95 est 1,5 fois plus élevée et au moins 0,5 s plus lente.

Les lignes vues dans moins de 5 foyers sont marquées « few », afin qu’un seul foyer inhabituel ne soit pas surinterprété. Avec une formule partenaire,
OpenBridge prépare ce rapport chaque mois à partir des fichiers envoyés par les testeurs du partenaire et les propriétaires volontaires (voir
[Plans](partners/PLANS.fr.md)).

## Comment c’est construit

`src/runtime/quality_reports.py` (tests dans `tests/runtime/test_quality_reports.py`). Le compteur écoute les mêmes
reçus que l’apprentissage des appareils, uniquement une fois que le propriétaire l’a activé ; une panne du compteur n’affecte jamais l’action.
