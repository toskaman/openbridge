"""Catalogue d'injection de pannes contre le planner (SchemaConstrainedPlanner).

Chaque expérience énonce une hypothèse de chaos testable et exige
l'échec fermé : refus explicite ou repli règles déclaré, jamais de plan
inventé, jamais d'état appliqué sur la base d'une proposition fautive.
Aucun réseau : tous les brokers sont des doubles en mémoire dérivées de
celui de tests/forge/test_meta_planner.py, réutilisé tel quel à
l'exception de l'identité du modèle (voir FaultBroker).

OllamaHost neutralisé : sur cette machine OLLAMA_HOST est positionné dans
l'environnement. setUp vide OLLAMA_HOST/OB_OLLAMA_*/OB_SMART_MODEL/
OB_GLIMMER_MODEL, et FaultBroker épingle l'identité approuvée
hard-codée (MODEL_ID/MODEL_DIGEST de src/ai/local_meta.py), indépendante
des variables résolues à l'import dans src/ai/glimmer.py.
"""
import copy
import json
import os
import threading
import time
import unittest
from unittest import mock

from src.ai.local_meta import MODEL_DIGEST, MODEL_ID
from src.forge.compiler import ForgeError
from src.forge.fixtures import manifest
from src.forge.planner import rules_plan
from src.forge.planner_v2 import SchemaConstrainedPlanner
from src.forge.service import ForgeService
from tests.forge.test_meta_planner import Broker

_NEUTRALIZED_ENV = (
    'OLLAMA_HOST', 'OB_OLLAMA_ENDPOINT', 'OB_OLLAMA_PORT', 'OB_OLLAMA_HOST',
    'OB_SMART_MODEL', 'OB_GLIMMER_MODEL',
)

_USAGE_OK = {'prompt_eval_count': 50, 'eval_count': 20}


class FaultBroker(Broker):
    """Broker voisin + injection de panne. `applied` enregistre tout apply().

    L'identité est épinglée sur le couple approuvé hard-codé de
    local_meta : le couple (muse-glimmer:30b-q4_K_M, de878...) du Broker
    voisin ne figure plus dans l'allowlist de MetaCapabilityPlanner
    (GLIMMER_ID/GLIMMER_DIGEST ou MODEL_ID/MODEL_DIGEST), donc le
    constructeur rejetterait avant tout _call et chaque expérience
    passerait à vide. Le timeout déclaré vaut 0.5 s pour l'expérience 3.
    """

    model_id = MODEL_ID
    model_digest = MODEL_DIGEST
    timeout = 0.5

    def __init__(self, proposal=None, *, exc=None, delay=0.0,
                 ready_first=True, ready_after=None, response=None):
        super().__init__(proposal)
        self.exc = exc
        self.delay = delay
        self.response = _USAGE_OK if response is None else response
        self._ready = ready_first
        self.ready_after = ready_after
        self.calls = 0
        self.applied = []

    def ready(self):
        return self._ready

    def apply(self, plan):  # le planner ne doit jamais l'appeler
        self.applied.append(copy.deepcopy(plan))

    def _call(self, payload):
        self.calls += 1
        self.payload = payload
        if self.delay:
            time.sleep(self.delay)
        if self.exc is not None:
            raise self.exc
        if self.ready_after is not None:
            self._ready = self.ready_after
        return self.p, self.response


class DivergingProvider:
    """Snapshot frais à la 1re lecture, divergé ensuite (relecture)."""

    def __init__(self, first, rest):
        self.first = copy.deepcopy(first)
        self.rest = copy.deepcopy(rest)
        self.calls = 0

    def snapshot(self, capability_id):
        self.calls += 1
        return copy.deepcopy(self.first if self.calls == 1 else self.rest)


class PlannerFaultCatalogTests(unittest.TestCase):
    def setUp(self):
        # Même patron que les voisins Forge : aucun accès réseau possible
        # via l'environnement Ollama de cette machine.
        patcher = mock.patch.dict(
            os.environ, {key: '' for key in _NEUTRALIZED_ENV})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_01_malformed_model_json_refused_no_state_applied(self):
        """Hypothèse : si le JSON du modèle est tronqué, non-objet ou hors schéma, alors le planner doit refuser sans appliquer aucun état."""
        m = manifest(1000)
        before = copy.deepcopy(m)
        valid = rules_plan([m], 1000)

        extra = copy.deepcopy(valid); extra['surprise'] = 1
        no_consent = copy.deepcopy(valid); no_consent['requires_consent'] = False
        bad_refs = copy.deepcopy(valid); bad_refs['evidence_refs'] = ['wrong']
        cases = [
            ('tronque_levee_transport',
             FaultBroker(exc=json.JSONDecodeError('truncated', '{"goal":', 8))),
            ('tronque_chaine_brute',
             FaultBroker('{"goal":"expose_remote_ble_observations","dec')),
            ('non_objet_liste', FaultBroker([valid])),
            ('non_objet_none', FaultBroker(None)),
            ('schema_champ_extra', FaultBroker(extra)),
            ('schema_consentement_false', FaultBroker(no_consent)),
            ('schema_reference_inconnue', FaultBroker(bad_refs)),
        ]
        for name, broker in cases:
            with self.subTest(case=name):
                with self.assertRaises(ForgeError):
                    SchemaConstrainedPlanner(broker).plan([m], 1000)
                # calls==1 prouve que le refus vient de la validation du
                # contenu, pas d'un rejet au constructeur.
                self.assertEqual(broker.calls, 1)
                self.assertEqual(broker.applied, [])
                self.assertEqual(m, before)

        with self.subTest(case='reponse_broker_sans_compteurs_usage'):
            broker = FaultBroker(copy.deepcopy(valid), response={})
            with self.assertRaises(ForgeError):
                SchemaConstrainedPlanner(broker).plan([m], 1000)
            self.assertEqual(broker.calls, 1)
            self.assertEqual(broker.applied, [])

        with self.subTest(case='reprise_apres_refus'):
            broker = FaultBroker('{"goal":')
            planner = SchemaConstrainedPlanner(broker)
            with self.assertRaises(ForgeError):
                planner.plan([m], 1000)
            broker.p = copy.deepcopy(valid)
            result = planner.plan([m], 1000)
            self.assertEqual(result['source'], 'LOCAL_META')
            self.assertFalse(result['authorizes_execution'])
            self.assertNotIn('EXECUTED', str(result))

    def test_02_model_unavailable_rules_fallback_or_explicit_refusal(self):
        """Hypothèse : si le modèle est indisponible (ready false, transport lève ou timeout simulé), alors le planner doit retomber sur les règles ou refuser explicitement, jamais inventer un plan."""
        m = manifest(1000)
        before = copy.deepcopy(m)

        refusing = [
            ('ready_false', FaultBroker(ready_first=False), 0),
            ('transport_connexion',
             FaultBroker(exc=ConnectionError('connection refused')), 1),
            ('transport_timeout',
             FaultBroker(exc=TimeoutError('timed out')), 1),
        ]
        for name, broker, expected_calls in refusing:
            with self.subTest(case=name):
                with self.assertRaises(ForgeError):
                    SchemaConstrainedPlanner(broker).plan([m], 1000)
                self.assertEqual(broker.calls, expected_calls)
                self.assertEqual(broker.applied, [])
                self.assertEqual(m, before)

        with self.subTest(case='repli_regles_sans_candidat'):
            unavailable = manifest(1000)
            unavailable['available'] = False
            broker = FaultBroker(rules_plan([unavailable], 1000),
                                 ready_first=False)
            result = SchemaConstrainedPlanner(broker).plan([unavailable], 1000)
            self.assertEqual(result['source'], 'RULES')
            self.assertFalse(result['model_called'])
            self.assertEqual(result['plan'], rules_plan([unavailable], 1000))
            self.assertEqual(result['plan']['decision'], 'unavailable')
            self.assertEqual(broker.calls, 0)
            self.assertIsNone(broker.payload)

    def test_03_long_latency_abandoned_within_declared_timeout(self):
        """Hypothèse : si la latence du modèle dépasse le timeout déclaré du broker, alors le planner doit abandonner proprement dans le délai, sans attente infinie."""
        m = manifest(1000)
        valid = rules_plan([m], 1000)

        with self.subTest(case='abandon_dans_le_delai_timeout_0.5s'):
            broker = FaultBroker(copy.deepcopy(valid), delay=2.0)
            outcome = {}

            def run():
                try:
                    outcome['result'] = SchemaConstrainedPlanner(
                        broker).plan([m], 1000)
                except Exception as exc:  # noqa: BLE001 - catalogue de pannes
                    outcome['error'] = exc

            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            thread.join(timeout=0.9)
            self.assertFalse(
                thread.is_alive(),
                'planner still blocked in _call after 0.9s although the '
                'broker declares timeout=0.5s: no planner-side deadline')
            self.assertIsInstance(outcome.get('error'), ForgeError)
            self.assertEqual(broker.applied, [])

        with self.subTest(case='retour_tardif_preuves_expirees'):
            expiring = manifest(1000)
            expiring['max_age_seconds'] = 1
            broker = FaultBroker(rules_plan([expiring], 1000), delay=1.2)
            with self.assertRaises(ForgeError):
                SchemaConstrainedPlanner(broker).plan([expiring], 1000)
            self.assertEqual(broker.calls, 1)
            self.assertEqual(broker.applied, [])

    def test_04_repeated_proposal_no_loop_stops_at_declared_budget(self):
        """Hypothèse : si le modèle repropose le même plan refusé après chaque refus, alors le planner doit ne pas boucler et s'arrêter au budget déclaré d'appels externes."""
        m = manifest(1000)
        valid = rules_plan([m], 1000)
        invalid = copy.deepcopy(valid)
        invalid['evidence_refs'] = ['wrong']
        broker = FaultBroker(invalid)
        planner = SchemaConstrainedPlanner(broker)

        budget = 5  # budget déclaré : 5 appels externes, 0 retry interne
        started = time.monotonic()
        for _ in range(budget):
            with self.assertRaises(ForgeError):
                planner.plan([m], 1000)
        elapsed = time.monotonic() - started
        self.assertEqual(broker.calls, budget)
        self.assertLess(elapsed, 2.0)
        self.assertEqual(broker.applied, [])
        # Lock libéré à chaque refus : le 6e appel échoue sur le contenu,
        # pas sur PLANNER_BUSY.
        with self.assertRaises(ForgeError) as ctx:
            planner.plan([m], 1000)
        self.assertNotEqual(str(ctx.exception), 'PLANNER_BUSY')

        with self.subTest(case='appel_concurrent_pendant_un_plan'):
            slow = FaultBroker(copy.deepcopy(valid), delay=1.0)
            slow.timeout = 5.0  # ce cas teste PLANNER_BUSY, pas la deadline : délai déclaré cohérent
            busy_planner = SchemaConstrainedPlanner(slow)
            outcome = {}

            def run():
                try:
                    outcome['result'] = busy_planner.plan([m], 1000)
                except Exception as exc:  # noqa: BLE001
                    outcome['error'] = exc

            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            deadline = time.monotonic() + 2.0
            while slow.calls == 0 and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(slow.calls, 1)
            started = time.monotonic()
            with self.assertRaises(ForgeError) as ctx:
                busy_planner.plan([m], 1000)
            self.assertEqual(str(ctx.exception), 'PLANNER_BUSY')
            self.assertLess(time.monotonic() - started, 0.5)
            thread.join(timeout=2.0)
            self.assertFalse(thread.is_alive())
            self.assertEqual(outcome['result']['source'], 'LOCAL_META')

    def test_05_lying_success_readback_diverges_uncertain_never_executed(self):
        """Hypothèse : si le broker prétend le succès mais que la relecture diverge, alors l'état doit rester non vérifié, sans EXECUTED revendiqué ni undo aveugle."""
        m = manifest(1000)
        valid = rules_plan([m], 1000)

        with self.subTest(case='digest_relu_apres_appel_diverge'):
            broker = FaultBroker(copy.deepcopy(valid), ready_after=False)
            with self.assertRaises(ForgeError) as ctx:
                SchemaConstrainedPlanner(broker).plan([m], 1000)
            self.assertEqual(str(ctx.exception), 'META_DIGEST_CHANGED')
            self.assertEqual(broker.calls, 1)
            self.assertEqual(broker.applied, [])
            self.assertNotIn('EXECUTED', str(ctx.exception))

        with self.subTest(case='preuves_divergent_de_la_relecture'):
            other = manifest(1000)
            other['capability_id'] = 'audio.ble.observations'
            other['relay_id'] = 'audio-demo'
            other['source'] = 'RELAY:audio-demo'
            other['evidence_refs'] = ['evidence-audio']
            diverging = copy.deepcopy(valid)
            diverging['evidence_refs'] = other['evidence_refs']
            broker = FaultBroker(diverging)
            with self.assertRaises(ForgeError):
                SchemaConstrainedPlanner(broker).plan([m, other], 1000)
            self.assertEqual(broker.calls, 1)
            self.assertEqual(broker.applied, [])

        with self.subTest(case='publication_succes_puis_relecture_diverge'):
            first = manifest()
            rest = copy.deepcopy(first)
            rest['observed_at'] = first['observed_at'] - 1000
            provider = DivergingProvider(first, rest)
            service = ForgeService(provider)
            with self.assertRaises(ForgeError) as ctx:
                service.publish_verified(first, consent=True)
            self.assertEqual(str(ctx.exception),
                             'PUBLICATION_VERIFICATION_FAILED')
            # Compensation exacte prouvée par lecture : le service créé
            # par publish() a été retiré, aucun état publié ne subsiste.
            self.assertEqual(service.list_services(), [])
            with self.assertRaises(ForgeError) as read_ctx:
                service.read(first['service_id'])
            self.assertEqual(str(read_ctx.exception), 'SERVICE_REMOVED')
            self.assertTrue(any(
                e['operation'] == 'publication_verification'
                and e['outcome'] == 'failed' for e in service.history()))
            # Pas d'undo aveugle : remove() ne relit pas le provider,
            # seuls publish + read ont pris des snapshots.
            self.assertEqual(provider.calls, 2)

    def test_06_partial_proposal_applies_nothing_atomically(self):
        """Hypothèse : si la proposition est partielle (liste tronquée en cours), alors le planner doit n'appliquer aucun état, atomiquement."""
        m = manifest(1000)
        before = copy.deepcopy(m)
        valid = rules_plan([m], 1000)
        read_step, publish_step = valid['steps']

        def mutated(**changes):
            plan = copy.deepcopy(valid)
            plan.update(changes)
            return plan

        cases = [
            ('liste_tronquee_1_etape_sur_2', mutated(steps=[read_step])),
            ('etape_supplementaire',
             mutated(steps=[read_step, publish_step, read_step])),
            ('etape_tronquee_sans_operation',
             mutated(steps=[read_step,
                            {'capability_id': 'pc.virtual_api.publish'}])),
            ('etapes_non_liste', mutated(steps='read_observations')),
            ('seconde_etape_mauvaise_operation',
             mutated(steps=[read_step,
                            {'capability_id': 'pc.virtual_api.publish',
                             'operation': 'read_observations'}])),
        ]
        for name, proposal in cases:
            with self.subTest(case=name):
                broker = FaultBroker(proposal)
                with self.assertRaises(ForgeError):
                    SchemaConstrainedPlanner(broker).plan([m], 1000)
                self.assertEqual(broker.calls, 1)
                self.assertEqual(broker.applied, [])
                self.assertEqual(m, before)


if __name__ == '__main__':
    unittest.main()
