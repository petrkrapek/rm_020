# Designový systém Release Manageru

Vzor je zdravotnický tiskopis: papír, předtištěné linky, políčka a modrá propiska. Každý scénář má ve verzi jedno políčko a tester ho vyplní. Celá aplikace odpovídá na dvě otázky: **co brání nasazení** a **co mám otestovat já**.

Soubory: hodnoty jsou v `static/css/tokens.css`, vzhled komponent v `static/css/styles.css`, jejich HTML v `static/js/ui.js`. Texty popisuje [ux-copy.md](ux-copy.md).

## Pravidla

1. Konkrétní barva, velikost písma ani stín se nepíšou jinam než do `tokens.css`. V JavaScriptu nejsou žádné atributy `style`.
2. Zelená, červená a jantarová patří výsledkům testů. Nepoužívají se jako dekorace.
3. Modrá (`--pen`) znamená, že se na prvek dá kliknout, nebo že je právě vybraný.
4. Barva nikdy nenese význam sama. Políčko má vždy i značku a vedle ní nebo v popisku text.
5. Na stránce je nejvýš jedno hlavní tlačítko (`btn-primary`).
6. Stín mají jen vrstvy nad stránkou: dialog, panel, hláška.
7. Pohyb je jen odpověď na akci: tah propisky po uložení testu a otočení šipky u skupiny. Respektuje `prefers-reduced-motion`.

## Tokeny

| Skupina | Tokeny | Použití |
|---|---|---|
| Papír | `--paper`, `--paper-form`, `--paper-shade` | list, pozadí stránky, boční menu |
| Linky | `--line`, `--line-control` | oddělení obsahu; okraje polí a tlačítek (kontrast nad 3 : 1) |
| Inkoust | `--ink`, `--ink-soft`, `--ink-faint` | text, vedlejší text, nápovědy a popisky |
| Propiska | `--pen`, `--pen-strong`, `--pen-soft` | akce, najetí myší, vybraný stav |
| Výsledky | `--ok*`, `--bad*`, `--wait*` | úspěch; chyba, blokr a rozpor; čekání a termín |
| Písmo | `--text-s` 13 px, `--text-m` 15, `--text-l` 18, `--text-xl` 23, `--text-2xl` 34 | menší než 13 px se nepoužívá |
| Mezery | `--s1` až `--s7` | 4, 8, 12, 16, 24, 32, 48 px |
| Zaoblení | `--radius-cell`, `-control`, `-sheet`, `-dialog` | roste s velikostí prvku |
| Políčko | `--cell-s` 20 px, `--cell-m` 28, `--cell-l` 60 | v textu, v řadě, u nadpisu |

Písmo je Atkinson Hyperlegible Next (hesla mají variantu Mono). Zřetelně odlišuje 0 a O nebo 1, l a I. Je přibalené v `static/fonts` pod licencí OFL, takže aplikace nepotřebuje internet.

## Komponenty

### Políčko scénáře: `statusCell()`, `scenarioCellButton()`, `statusLabel()`

| Stav | Třída | Značka |
|---|---|---|
| Úspěšný | `cell-passed` | zelená fajfka |
| Neúspěšný | `cell-failed` | červený křížek |
| Neúspěšný, blokr | `cell-blocker` | bílý křížek na plné červené |
| Rozpor dvojí kontroly | `cell-conflict` | znak nerovná se |
| Čeká na 2. kontrolu | `cell-blind_waiting` | jedna tečka plná, druhá prázdná |
| Neprovedený | `cell-pending` | prázdné políčko |
| Nelze otestovat | `cell-not_testable` | proškrtnuté políčko |
| Po termínu | navíc `is-overdue` | jantarový růžek, kombinuje se s ostatními |

- `statusLabel()` přidá k políčku text. Použijte ho všude, kde je na text místo.
- `scenarioCellButton()` je tlačítko, které otevře detail. Čtečka přečte název scénáře i výsledek.
- Samotné `statusCell()` je pro čtečky skryté, text proto musí být vedle něj.

### Tlačítko: `btn`

| Varianta | Kdy |
|---|---|
| `btn-primary` | hlavní akce stránky nebo dialogu |
| `btn` | ostatní akce |
| `btn-quiet` | vedlejší akce v řádku a Obnovit |
| `btn-ok`, `btn-bad-outline` | jen zápis výsledku testu a jemu odpovídající volby |
| `btn-bad` | potvrzení nevratné akce v dialogu |

Velikosti: výchozí 38 px, `btn-s` 32 px. Stavy: výchozí, najetí, fokus (dvojitý kroužek `--focus-ring`), neaktivní.

### Pole: `field`

Popisek je vždy viditelný a placeholder ukazuje jen příklad. Nepovinná pole mají v popisku „(nepovinné)“, povinná se neoznačují. Chybu u konkrétního pole vypíše `fieldError()`, chybu celého formuláře `errorNotice()` nahoře v dialogu.

### Dialog a panel: `openModal()`, `openDrawer()`

Fokus zůstává uvnitř a po zavření se vrátí tam, odkud uživatel přišel. Escape zavře jen horní vrstvu. Formulář odešle i Enter.

### Další

| Komponenta | Funkce nebo třída | Poznámka |
|---|---|---|
| Závěr | `verdict()` v `dashboard.js` | jedna věta o stavu verze; aplikace nikdy netvrdí, že se verze může nasadit |
| Filtr | `filter` | počet se počítá stejnou podmínkou jako výpis, takže vždy sedí |
| Souhrn počtů | `tallyList()` | rozpory a 2. kontrola se nepočítají mezi neprovedené |
| Štítek | `tag()` | doplňující informace, ne výsledek testu |
| Upozornění | `notice()` | `ok`, `bad`, `wait`, neutrální |
| Údaje | `facts()` | dvojice popisek a hodnota |
| Hláška | `toast()` | jen poslední; úspěch 4 s, chyba 9 s |
| Tabulka | `table` | pod 860 px se rozloží na řádky, popisky bere z `data-label` |

## Audit původního stavu (24. 12. 2026)

| Oblast | Původně | Nyní |
|---|---|---|
| Barvy zapsané mimo tokeny | 47 výskytů, 22 různých odstínů | 0 |
| Řádky s atributem `style` v JavaScriptu | 100 | 0 |
| Velikosti písma | 26, nejmenší asi 9 px | 5, nejmenší 13 px |
| Zápis stavu testu | štítek, číslo ve štítku, pruh i znak ✓ ✕ ⊘ | jedno políčko |
| Ovládání klávesnicí | řádky tabulek a nahrání snímku jen myší, dialog fokus nedržel | vše dostupné |
| Písmo | Inter se nepřibaloval, vzhled závisel na počítači | přibalené |

Kontrast textu ve všech použitých dvojicích je nad 4,5 : 1, okrajů ovládacích prvků nad 3 : 1.

## Co systém zatím neřeší

- **PDF report** má vlastní barvy a písmo v `app/pdf_report.py`. Sjednocené jsou jen termíny.
- **Tmavý režim** není. Stačilo by doplnit druhou sadu hodnot v `tokens.css`.
