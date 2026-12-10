# SPDX-License-Identifier: AGPL-3.0-only
"""The air question corpus, shared by the unit test and the live bench.

One list, one owner. tests/unit/test_airquality_qa.py checks every line against `classify()` and
`answer()`; scripts/verify/airquality_ask_bench.py asks the same sentences through the running API and
checks the language, the intent and the absence of numbers. Add a phrase here once: the two checks
can no longer drift apart without a failure.

Each line is (question, expected intent, expected language). The shapes are real: word order, missing
accents, synonyms, French and English, and a few sentences that are not about the air.
"""

PHRASES = [
    # French: status, with accents, without accents, with word-order variants.
    ("Quelle est la qualité de l'air ?", 'status', 'fr'),
    ("Quel est la qualité de l'air ?", 'status', 'fr'),
    ("Comment est l'air ?", 'status', 'fr'),
    ("Comment va la qualité de l'air ?", 'status', 'fr'),
    ("L'air est-il bon ?", 'status', 'fr'),
    ("Est-ce que l'air est sain ?", 'status', 'fr'),
    ("Est-ce que l'air est bon ?", 'status', 'fr'),
    ("Est ce que l air est bon ?", 'status', 'fr'),
    ("Je peux respirer ?", 'status', 'fr'),
    ("Est-ce que c'est dangereux ?", 'status', 'fr'),
    ("C'est bon ?", 'status', 'fr'),
    ("Est-ce qu'il y a assez d'air ?", 'status', 'fr'),
    ("Est-ce que l'air est mauvais dans la chambre ?", 'status', 'fr'),
    ("Quelle est la qualite de l air", 'status', 'fr'),
    # French: particles.
    ("Y a-t-il des particules ?", 'pm', 'fr'),
    ("Il y a de la poussière ?", 'pm', 'fr'),
    ("Quelqu'un fume ?", 'pm', 'fr'),
    ("Est-ce que quelqu'un vapote ?", 'pm', 'fr'),
    ("Il y a de la fumée dans la pièce ?", 'pm', 'fr'),
    ("Il y a des particules dans l'air ?", 'pm', 'fr'),
    ("Quel est le niveau de particules ?", 'pm', 'fr'),
    # French: CO2.
    ("Y a-t-il trop de CO2 ?", 'co2', 'fr'),
    ("Le dioxyde de carbone est élevé ?", 'co2', 'fr'),
    ("Est-ce qu'il y a trop de dioxyde de carbone ?", 'co2', 'fr'),
    ("Le CO2 monte ?", 'co2', 'fr'),
    ("Le dioxyde de carbone monte ?", 'co2', 'fr'),
    # French: action, why, health, device, threshold, greetings.
    ("Faut-il ouvrir la fenêtre ?", 'action', 'fr'),
    ("Qu'est-ce que je dois faire ?", 'action', 'fr'),
    ("Comment améliorer l'air ?", 'action', 'fr'),
    ("Comment aérer la pièce ?", 'action', 'fr'),
    ("Ouvre la fenêtre", 'action', 'fr'),
    ("Ouvre la porte", 'action', 'fr'),
    ("Puis-je dormir ici ?", 'unclear', 'fr'),
    ("Can my dog stay?", 'unclear', 'en'),
    ("Il faut aérer ?", 'action', 'fr'),
    ("Faut-il aérer ?", 'action', 'fr'),
    ("Je dois ouvrir les fenêtres ?", 'action', 'fr'),
    ("La pièce est bien aérée ?", 'action', 'fr'),
    ("Pourquoi l'air est mauvais ?", 'why', 'fr'),
    ("Pourquoi il y a du CO2 ?", 'why', 'fr'),
    ("Mon bébé peut rester ?", 'health', 'fr'),
    ("Est-ce que c'est sûr pour un enfant ?", 'health', 'fr'),
    ("Quel capteur utilisez-vous ?", 'device', 'fr'),
    ("Quels sont les seuils ?", 'threshold', 'fr'),
    ("Bonjour", 'greeting', 'fr'),
    ("Merci", 'thanks', 'fr'),
    # English.
    ("How is the air?", 'status', 'en'),
    ("What is the air quality?", 'status', 'en'),
    ("Is the air good?", 'status', 'en'),
    ("Can I breathe?", 'status', 'en'),
    ("Is it safe?", 'status', 'en'),
    ("Are there particles?", 'pm', 'en'),
    ("Is there smoke?", 'pm', 'en'),
    ("Is someone vaping?", 'pm', 'en'),
    ("Is there dust?", 'pm', 'en'),
    ("Is there too much CO2?", 'co2', 'en'),
    ("Should I open the windows?", 'action', 'en'),
    ("What should I do?", 'action', 'en'),
    ("How can I improve the air?", 'action', 'en'),
    ("Why is the air bad?", 'why', 'en'),
    ("Is it safe for my baby?", 'health', 'en'),
    ("Which sensor do you read?", 'device', 'en'),
    ("What are the limits?", 'threshold', 'en'),
    ("Hello", 'greeting', 'en'),
    ("Thanks", 'thanks', 'en'),
    # Sentences that are not about the air: they must say they did not understand.
    ("Quelle heure est-il ?", 'unclear', 'fr'),
    ("Qu'est-ce que tu manges ?", 'unclear', 'fr'),
    ("What time is it?", 'unclear', 'en'),
]
