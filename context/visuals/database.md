# Datenbankstruktur

[Visuelle Übersicht](README.md)

Die drei Ausschnitte zeigen Beziehungen aus den Django-Modellen. Sie sind kein vollständiger Tabellenauszug. Die Namen stehen für Modelle, nicht für physische Tabellennamen. Ein Kreis markiert eine optionale Zuordnung.

## Lager und Teilnahme

```mermaid
erDiagram
    CAMP ||--o{ PARTICIPANT : umfasst
    CAMP ||--o| CAMP_KIOSK_ACCESS : hat
    CAMP ||--o{ SHIFT : plant
    PARTICIPANT ||--o{ PARTICIPANT_FAMILY_MEMBER : umfasst
    PARTICIPANT ||--o{ ATTENDANCE_DAY : Konto
    PARTICIPANT_FAMILY_MEMBER |o--o{ ATTENDANCE_DAY : Familienziel
    PARTICIPANT ||--o{ MEAL_SIGNUP : Konto
    PARTICIPANT_FAMILY_MEMBER |o--o{ MEAL_SIGNUP : Familienziel
    SHIFT ||--o{ SHIFT_ASSIGNMENT : Belegung
    PARTICIPANT ||--o{ SHIFT_ASSIGNMENT : Konto
    PARTICIPANT_FAMILY_MEMBER |o--o{ SHIFT_ASSIGNMENT : Familienziel
```

Das Teilnehmerkonto bleibt bei Anwesenheit, Essen und Diensten die Pflichtreferenz. Die optionale Familienreferenz benennt eine bestimmte Person desselben Kontos.

## Zustimmung und Nachweis

```mermaid
erDiagram
    CAMP ||--o{ CAMP_CONSENT_DEFINITION_VERSION : versioniert
    PARTICIPANT |o--o| CONSENT_PROFILE : Profil
    PARTICIPANT_FAMILY_MEMBER |o--o| CONSENT_PROFILE : Familienprofil
    CONSENT_PROFILE ||--o{ CONSENT_GUARDIAN_CONTACT : Kontakte
    CONSENT_GUARDIAN_CONTACT ||--o{ CONSENT_GUARDIAN_INVITE : Einladung
    CAMP_CONSENT_DEFINITION_VERSION ||--o{ CONSENT_GUARDIAN_INVITE : "für"
    CONSENT_PROFILE ||--o{ CONSENT_SUBMISSION : Einreichungen
    CAMP_CONSENT_DEFINITION_VERSION ||--o{ CONSENT_SUBMISSION : Nachweisversion
    CONSENT_GUARDIAN_CONTACT |o--o{ CONSENT_SUBMISSION : Portalzuordnung
```

ConsentProfile gehört **genau einem** Teilnehmer oder Familienmitglied, nie beiden. Das erzwingt ein Datenbank-Constraint. Die optionale Portalzuordnung an einer Einreichung ist nicht der Offline-Unterzeichner; diese separate Beziehung ist nicht dargestellt.

## Geld und Abrechnung

```mermaid
erDiagram
    CAMP ||--o{ PRICE_RULE : Preisregeln
    PARTICIPANT ||--o{ CHARGE : Buchungen
    PARTICIPANT ||--o{ PAYMENT : Zahlungen
    PARTICIPANT ||--o{ CREDIT_PAYOUT : Auszahlungen
    CAMP ||--o{ EXPENSE : Auslagen
    PARTICIPANT |o--o{ EXPENSE : optional_vorgestreckt
    EXPENSE ||--o{ EXPENSE_ALLOCATION : Aufteilung
    PARTICIPANT ||--o{ EXPENSE_ALLOCATION : Anteil
    CAMP ||--o{ SETTLEMENT_RUN : Versionen
    SETTLEMENT_RUN |o--o{ SETTLEMENT : Snapshots
    PARTICIPANT ||--o{ SETTLEMENT : Ergebnisse
```

Die Zuordnung einer Abrechnung zu einem Lauf ist im Modell optional. Preisregeln wirken fachlich auf Buchungen; Charge hat dafür keinen Fremdschlüssel auf PriceRule. Diese fachliche Abhängigkeit ist deshalb keine ER-Kante.

**Quelle:** [Django-Modelle und Constraints](../../src/billing/models.py), insbesondere [Profil-Constraint](../../src/billing/models.py#L2884-L2962).
