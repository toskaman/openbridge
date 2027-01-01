package fr.openbridge.companion;
class WakeGuardCheck {
    public static void main(String[] args) {
        int checked = 0;
        for (String phrase : new String[] {"n'allume pas la lampe", "ne pas allumer le module sport", "je ne veux pas ouvrir le menu",
            "j'ai allumé la lampe", "don't turn on the lamp", "don't stop the workout", "she said open the menu", "stop sport and go back",
            "ne change pas de profil", "activate the module later", "active le profil dans dix minutes",
            "n'active jamais le module GPS", "n’ouvre rien", "ni le menu ni le profil", "annuler le changement de profil",
            "laisse tomber le module sport", "je t’ai demandé de changer de profil", "on a démarré la séance",
            "vous avez arrêté le chrono", "active le profil si je rentre", "active le module demain soir",
            "arrête le chrono après la course", "active le module à 18 heures", "active le module ou le profil",
            "démarre la séance arrête la séance", "what happens if I change profiles", "wouldn't you start my workout",
            "was the timer stopped", "I started my workout", "start my workout unless I cancel", "start my workout at noon",
            "stop my workout or change profile", "activate the module but keep the profile", "never mind the timer",
            "active le profil sans ouvrir le menu", "sans activer le profil sport", "active le module, oublie ça",
            "active le profil, tant pis", "aucune activation du profil", "ouvre le menu, attends",
            "active le module, attendez", "nactive pas le profil", "nouvre le menu", "nallume la lampe",
            "start the timer, wait", "start my workout, scratch that", "avoid starting the timer",
            "enable the profile without starting the workout", "start a workout, hold on", "dontstart my workout",
            "start my workout stop the timer", "switch the module on after dinner", "turn on the GPS module when I leave"}) {
            checked++;
            if (WakeService.isDirectOrder(WakeService.afterWake("OK Bridge " + phrase))) throw new AssertionError(phrase);
        }
        for (String phrase : new String[] {"allume la lampe du salon","next", "active le module sport", "start my workout",
                "sélectionne le profil vélo", "augmente la luminosité", "ouvre le menu", "stop the timer",
                "please enable the GPS module"}) {
            checked++;
            if (!WakeService.isDirectOrder(WakeService.afterWake("OK Bridge " + phrase))) throw new AssertionError(phrase);
        }
        for (int limit : new int[] {100, 266}) {
            if (WakeService.clipDecision(0, limit - 1, limit) != WakeService.ClipDecision.LISTEN
                    || WakeService.clipDecision(19, limit, limit) != WakeService.ClipDecision.DISCARD
                    || WakeService.clipDecision(0, limit + 1, limit) != WakeService.ClipDecision.DISCARD
                    || WakeService.clipDecision(20, limit, limit) != WakeService.ClipDecision.TRANSCRIBE
                    || WakeService.clipDecision(21, limit - 1, limit) != WakeService.ClipDecision.TRANSCRIBE) {
                throw new AssertionError("Unsafe utterance boundary at " + limit);
            }
            checked += 5;
        }
        System.out.println(checked + " wake guard checks passed");
    }
}
