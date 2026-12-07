# Set wire colours

This page tells you how to give each signal (power, return, CAN high, ...) a wire colour. The wire list and the build workbook then show the colour, and the harness drawings (if you export them) draw it. To give a colour to **one wire** only, use the **Edit wire** tab ([edit a wire](edit-a-wire.md)). That wire then keeps its colour, also when the signal has a different colour.

**Examples** (practice projects): `harness-design-studio new practice --template flatsat` makes a project that sets the colours by signal (`PWR` red, `RTN` black, `CANH` yellow, `CANL` green); `--template splice-by-hand` has the colours red and black on the wires that are drawn by hand.

## Before you start

- You have a generated project ([generate harnesses](generate-harnesses.md)). The command-line examples use `wheel-link` from `harness-design-studio new wheel-link --template first-steps`, generated with `harness-design-studio generate wheel-link`.
- The tool defines **no colours of its own**. A signal that has no colour is drawn grey. In the build workbook, the cut list shows `to fill in` in an amber cell, and **Start here** shows *Wires without a colour* with `TO FIX`. The rule of your programme tells you which colour a signal gets.
- The colours come from the IEC 60757 list: black (BK), brown (BN), red (RD), orange (OG), yellow (YE), green (GN), blue (BU), violet (VT), grey (GY), white (WH), pink (PK), turquoise (TQ).
- The drawing writes the two-letter code next to the wire. The build workbook shows the colour as a coloured cell with its name and code (`red (RD)`). Thus a print in grey scale keeps the information.

## 1. In the app

1. Select **Edit > Wire colours…**. In the Systems engineer role the Edit menu does not show it: find it with Ctrl+K.
2. The window **Wire colours** opens. It lists each signal name of the interface types that the project uses (for example `PWR`, `RTN`, `TX+`, `CANH`).
3. For each signal, select **no colour** or a colour with its code, for example *red (RD)*.
4. Click **Save**. The app shows *Wire colours saved. Generate the harnesses to apply them.* The save is one undo step.
5. Click **Generate**, then **Apply** ([generate harnesses](generate-harnesses.md)). The wires get the colours. The **Colour** column of the wire table in the **Harness** tab and of the wire list in **Lists** shows them.
6. Click **Export…** to write the build workbook and the lists with the colours. If you want the drawings with the colours, tick **Include the PDF drawings** ([export the outputs](export-the-outputs.md)).

If the project has no interface types with signals, the window shows *The project has no interface types with signals yet.*

The app steps come from the code of the program. Nobody did them on a screen.

## 2. On the command line or in the project file

The setting is the key `wire_colour_by_signal` in `config/generation.json`. Use the command line or a script to set it.

1. If the project is open in the app, close it. If you do not close it, click **Reload** in the app after the change.
2. Set the whole table in one command:

   ```
   harness-design-studio settings wheel-link --set 'generation.wire_colour_by_signal={"PWR": "red", "RTN": "black"}'
   ```

   ```
   generation.wire_colour_by_signal = PWR: red, RTN: black
   1 value(s) set.
   ```

3. Generate and export:

   ```
   harness-design-studio generate wheel-link
   harness-design-studio export wheel-link
   ```

   ```
   0 added, 1 changed, 1 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
   2 interfaces and 6 wires checked: 0 error(s)
   35 files written to wheel-link/outputs (model <hash>).
   Build workbooks: wheel-link/outputs/harnesses/W001/W001_build.xlsx, wheel-link/outputs/harnesses/W002/W002_build.xlsx.
   ```

You can also edit the file. Put the key inside `values`, and do not change the remainder of the file ([the shape of a config file](fill-in-engineering-values.md#the-shape-of-a-config-file)):

```
"wire_colour_by_signal": {
  "PWR": "red",
  "RTN": "black"
}
```

**The result.** Only the power harness W002 changed, because the RS-422 signals have no colour. In `outputs/harnesses/W002/wirelist.csv` the `Colour` column shows:

```
W002-001,PWR,IF-001,W002-P1,1,W002-P2,1,pending,EX-WIRE-SINGLE,red,,W002-S1,
W002-002,RTN,IF-001,W002-P1,2,W002-P2,2,pending,EX-WIRE-SINGLE,black,,W002-S1,
```

The gauge is `pending` because this project has no engineering values ([fill in the engineering values](fill-in-engineering-values.md)). In the cut list of `W002_build.xlsx`, the *Colour* cells show `red (RD)` and `black (BK)` and have these colours. In the drawing (written with `--drawings`), the two wires have the text `W002-001  RD` and `W002-002  BK`.

## Rules to know

- A wire between two different signals has a label such as `TX+/RX+`. The tool looks for the full label in the table first, then for each signal name in turn. The wire gets the first colour that it finds.
- A wire that has its own colour (set in the **Edit wire** tab, or in the file) keeps it. The tool uses the signal colour only for a wire that has no colour.
- If you change the colours and generate again, the wires get the new colours.
- You can type a colour that is not in the list (for example `mauve`). The tool keeps the text. The drawing writes it as text (six letters or less) and draws the wire grey. The build workbook writes the text in a grey cell. The list in the app shows only the 12 colours.
- The tool also reads a two-letter code (`BK`) in the file.

## Common mistakes

- **The colours do not show after you save the window.** The save only records the selection. Generate the harnesses, then export.
- **The key `wire_colour_by_signal` is at the top level of the file.** Put it inside `values`. If you do not, the tool refuses the file ([fill in the engineering values](fill-in-engineering-values.md#the-shape-of-a-config-file)).
- **You expect the tool to know the correct colours.** It does not. The wiring rules of your programme decide them.

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), [`CONFIG.md`](../CONFIG.md).

Next: [export the outputs](export-the-outputs.md), [release a harness](release-a-harness.md)
