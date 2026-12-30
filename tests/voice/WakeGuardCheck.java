package fr.openbridge.companion;
class WakeGuardCheck {
    public static void main(String[] args) {
        for (String phrase : new String[] {"n'allume pas la lampe", "ne pas allumer le module sport", "je ne veux pas ouvrir le menu",
            "j'ai allumé la lampe", "don't turn on the lamp", "don't stop the workout", "she said open the menu", "stop sport and go back",
            "ne change pas de profil", "activate the module later", "active le profil dans dix minutes"}) {
            if (WakeService.isDirectOrder(WakeService.afterWake("OK Bridge " + phrase))) throw new AssertionError(phrase);
        }
        for (String phrase : new String[] {"allume la lampe du salon","next", "active le module sport", "start my workout"})
            if (!WakeService.isDirectOrder(WakeService.afterWake("OK Bridge " + phrase))) throw new AssertionError(phrase);
        System.out.println("15 wake guard checks passed on host JVM");
    }
}
