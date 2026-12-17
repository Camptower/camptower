# Datenbankstruktur: UML-Klassendiagramme

[Visuelle Übersicht](README.md)

Drei Sichten zeigen die wichtigsten Django-Modellbeziehungen. Multiplizitäten stehen am jeweiligen Klassenende: `1` ist verpflichtend, `0..1` optional und höchstens eins, `0..*` optional und mehrfach. Die Diagramme sind kein vollständiges physisches Datenbankschema.

## Lager und Teilnahme

```mermaid
classDiagram
    Camp "1" -- "0..*" Participant : umfasst
    Camp "1" -- "0..1" CampKioskAccess : hat
    Camp "1" -- "0..*" Shift : plant
    Participant "1" -- "0..*" ParticipantFamilyMember : umfasst
    Participant "1" -- "0..*" AttendanceDay : Konto
    ParticipantFamilyMember "0..1" -- "0..*" AttendanceDay : Familienziel
    Participant "1" -- "0..*" MealSignup : Konto
    ParticipantFamilyMember "0..1" -- "0..*" MealSignup : Familienziel
    Shift "1" -- "0..*" ShiftAssignment : Belegung
    Participant "1" -- "0..*" ShiftAssignment : Konto
    ParticipantFamilyMember "0..1" -- "0..*" ShiftAssignment : Familienziel
```

Das Teilnehmerkonto bleibt bei Anwesenheit, Essen und Diensten die Pflichtreferenz. Die optionale Familienreferenz benennt eine bestimmte Person desselben Kontos.

## Zustimmung und Nachweis

```mermaid
classDiagram
    Camp "1" -- "0..*" CampConsentDefinitionVersion : versioniert
    Participant "0..1" -- "0..1" ConsentProfile : Profil
    ParticipantFamilyMember "0..1" -- "0..1" ConsentProfile : Familienprofil
    ConsentProfile "1" -- "0..*" ConsentGuardianContact : Kontakte
    ConsentGuardianContact "1" -- "0..*" ConsentGuardianInvite : Einladung
    CampConsentDefinitionVersion "1" -- "0..*" ConsentGuardianInvite : Pflichtversion
    ConsentProfile "1" -- "0..*" ConsentSubmission : Einreichungen
    CampConsentDefinitionVersion "1" -- "0..*" ConsentSubmission : Nachweisversion
    ConsentGuardianContact "0..1" -- "0..*" ConsentSubmission : Portalzuordnung
```

`ConsentProfile` gehört **genau einem** Teilnehmenden oder Familienmitglied, nie beiden. Das erzwingt ein Datenbank-Constraint. Die optionale Portalzuordnung ist nicht der Offline-Unterzeichner; diese separate Beziehung bleibt hier ausgelassen.

## Geld und Abrechnung

```mermaid
classDiagram
    Camp "1" -- "0..*" PriceRule : Preisregeln
    Participant "1" -- "0..*" Charge : Buchungen
    Participant "1" -- "0..*" Payment : Zahlungen
    Participant "1" -- "0..*" CreditPayout : Auszahlungen
    Camp "1" -- "0..*" Expense : Auslagen
    Participant "0..1" -- "0..*" Expense : optional vorgestreckt
    Expense "1" -- "0..*" ExpenseAllocation : Aufteilung
    Participant "1" -- "0..*" ExpenseAllocation : Anteil
    Camp "1" -- "0..*" SettlementRun : Versionen
    SettlementRun "0..1" -- "0..*" Settlement : Snapshots
    Participant "1" -- "0..*" Settlement : Ergebnisse
```

Die Zuordnung einer Abrechnung zu einem Lauf ist optional. Preisregeln wirken fachlich auf Buchungen; `Charge` hat keinen Fremdschlüssel auf `PriceRule`. Diese fachliche Abhängigkeit ist hier keine Assoziation.

**Quelle:** [Django-Modelle und Constraints](../../src/billing/models.py), insbesondere [Profil-Constraint](../../src/billing/models.py#L2884-L2962).
