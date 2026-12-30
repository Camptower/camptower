# Informationsmails aus der Essensverwaltung

Unter „Benachrichtigung senden“ führt die Essensübersicht zu
`/camps/<id>/emails/information/`. Für „E-Mail“ und die Kombination mit Push
entsteht nach der Bestätigung derselbe Typ von Informationsmail. Die Anwendung
unterscheidet hier nicht nach Anlass oder Rolle. Automatische Erinnerungen an
Essensfristen und offene Bestellungen nutzen ausschließlich Push.

Auf Main `24ebcba` enthielt die HTML-Alternative bereits maskierten Text in
einem Absatz. Der [Worker](../../../src/billing/email_delivery.py) behält
den gespeicherten Klartext mit Absender als ersten MIME-Teil. Für den zweiten
Teil setzt die [Vorlage](../../../src/templates/billing/information_email.html)
den Betreff als Titel und Überschrift. Django maskiert den Betreff und wandelt
den Text mit `linebreaks` in maskierte Absätze und Zeilenumbrüche um.
Die Vorlage benötigt weder Bilder noch externe Schriftarten. Inline-Stile
tragen die Grunddarstellung, sofern der Client sie unterstützt.

Der [Versandtest](../../../tests/test_email_delivery.py) prüft mit
`-k meal_information_mime` den Weg von der Essensübersicht bis zur lokalen
MIME-Nachricht einschließlich eines wiederholten Bestätigungsversuchs.

## Darstellung mit synthetischen Daten

`CAMPTOWER_UI_EVIDENCE=1 npx playwright test information_email_layout`
erzeugt die Ansichten in den Playwright-Testausgaben für Chromium, Firefox und
WebKit. Der [Test](../../../tests/e2e/information_email_layout.spec.js) prüft
auch lange Wörter bei entferntem Styleblock. Die Bilder zeigen die gerenderte
Vorlage in Chromium. Ein echter Versand oder eine Prüfung in installierten
Mailclients fand nicht statt. Clients können eigene Farben erzwingen.

![Helle Desktopansicht bei 960 × 480 Pixeln](meal-960.png)

![Dunkle Mobilansicht bei 320 × 480 Pixeln](meal-320.png)
