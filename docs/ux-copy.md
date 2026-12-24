# Texty v Release Manageru

Čtenář je lékař, sestra nebo pracovník IT, který testuje vedle své běžné práce. Texty mu mají říct, co se stalo a co má udělat.

## Pravidla

1. Tlačítko říká, co se stane: „Uložit neúspěšný test“, ne „Potvrdit“. Stejné sloveso má i nadpis dialogu a následná hláška.
2. Chyba říká, co se stalo a jak to napravit. Neomlouvá se a nepoužívá technické pojmy.
3. Prázdný stav vysvětlí, co se tu objeví, případně nabídne první krok.
4. Potvrzovací dialog pojmenuje akci v otázce a popíše důsledek. Nepíše se „Opravdu chcete…?“.
5. Uživateli vykáme. V minulém čase volíme tvar, který sedí všem: „Tento scénář už jste otestovali.“
6. Počty skloňuje funkce `plural()`: 1 blokr, 2 blokry, 5 blokrů.
7. Bez verzálek, šipek v tlačítkách a zkratek, které nejsou ve slovníku.

## Slovník

| Používáme | Nepoužíváme | Význam |
|---|---|---|
| scénář | | předpis, co a jak otestovat |
| test | | scénář v konkrétní verzi |
| blokr, blokry, blokrů | blokery | chyba, se kterou nejde verzi nasadit |
| hlavní tester, zástup | slot 1, slot 2, S1, S2, zástupce | kdo skupinu testuje |
| delegát | ad hoc delegát | kdo je v jedné verzi zastoupí |
| 1. a 2. kontrola | slot, část testu | kroky dvojí slepé kontroly |
| rozpor | konflikt | testeři došli k různým výsledkům |
| požadavek v helpdesku | HD odkaz, HD | hlášení chyby dodavateli |
| přehled verze | dashboard | úvodní obrazovka |
| Moje testy | fronta testů | co čeká na přihlášeného testera |
| Stáhnout z testování | Stáhnout | ukončení verze (nezaměnit se stažením PDF) |
| uzavřená verze | uzamčená, archivovaná | nasazená, zamítnutá nebo stažená verze |

Názvy výsledků (Úspěšný, Neúspěšný, Nelze otestovat, Neprovedený) se shodují s PDF reportem. Neměňte je jen na jednom místě.

## Nejdůležitější změny

| Kde | Původně | Nyní | Proč |
|---|---|---|---|
| Správa verzí | Stáhnout | Stáhnout z testování | tlačítko bylo vedle PDF reportu a působilo jako stažení souboru, přitom verzi nevratně uzavře |
| Přehled | pět dlaždic s čísly | Nasazení brání 2 blokry | odpověď místo podkladů |
| Přehled | Neprovedené (5), po kliknutí 4 řádky | rozpory a 2. kontrola mají vlastní filtr | číslo souhlasí s výpisem |
| Nasazení | 2 nevyřešený blokr | 2 blokry a 1 nedokončený test | skloňování |
| Delegace | Ad hoc delegát (slot 1 — hlavní) | Místo hlavního testera | srozumitelné bez znalosti systému |
| Rozpor | předvybráno „Úspěšný“ | Vyberte výsledek | rozhodnutí nejde uložit omylem |
| Chyba | String should have at least 2 characters | Celé jméno: zadejte alespoň 2 znaky. | česky a s názvem pole |
| Archivace scénáře | o otevřených verzích mlčela | Jeho neprovedené testy se odeberou z otevřených verzí. | popisuje skutečný důsledek |
| Přihlášení | např. admin | bez příkladu | neprozrazuje název výchozího účtu |
