# Redundancy and zones

This page is for the person who adds a backup (redundant) chain to a design. It tells you how to make the redundant devices and how to correct a link between the nominal and the redundant chain. It also tells you how zones (lanes) work.

**Examples** (practice projects): `harness-design-studio new practice --template small-satellite` makes 14 devices with nominal and redundant chains; `--template flatsat` makes a bench on lanes, generated with one harness for each pair of zones (`per_zone_pair`). [Examples](examples.md) lists the example of each feature.

## Before you start

- You have a project with devices and links ([draw the design](draw-the-design.md)). The examples on this page use `first-steps`.
- **Nominal** is the main chain of devices. **Redundant** is its backup chain. The default rules keep the two chains apart: a harness or a connector does not carry both chains (`forbid_nominal_with_redundant` in `config/segregation.json`). The purpose is that one failure does not stop both chains ([glossary](../GLOSSARY.md)).
- A **zone** is a location on the spacecraft, for example a panel or a compartment. On the diagram, a zone is a vertical **lane** ([glossary](../GLOSSARY.md)).
- To see the diagram as a Systems engineer, press **Model** in the rail. Press **Show panels** in the top bar when a step needs the **Inspector** or the **Project** tab ([draw the design](draw-the-design.md#before-you-start)).
- The Systems engineer and the AIT engineer roles do not list **Create redundant copy**, **Add zone…** and **Connect with an interface type…** in the **Edit** menu. Find them with Ctrl+K.

The app steps come from the texts and the code of the program. Nobody did them on a screen. The numbers and messages on this page come from the same program code and from the command line.

## Say how many: the number of devices (new in 1.8.0)

The number of a device is the usual way to ask for redundancy.

1. Select the device in the **Devices** tab.
2. Increase **Number of these devices**, for example from 1 to 2.
3. Press **Add copies**.

With 2, the tool adds the twin `PCDU1-R` of [section 1](#1-make-a-redundant-copy-of-a-device). With 3, it also adds `PCDU1-3`, and so on, up to 10. Each copy gets the connectors of the device. Each link of the device is mirrored where the other end has a free connector. All of it is one undo step. The **Add device** window has the same field: it makes the device and its copies together. The details are in [use the library](use-the-library.md#4-a-number-of-the-same-device).

The rest of this page shows the older procedure: a copy made on the redundant chain. It gives the same result for the second device.

## 1. Make a redundant copy of a device

1. Select a device, for example `PCDU1`.
2. Press **Create redundant copy** above the diagram or in the **Inspector**. You can also choose **Edit > Create redundant copy**. As a Systems engineer, the button is in the **More** menu above the diagram.
3. Read the message. A twin shows in the next lane: `PCDU1-R`, with the name "Power unit 1 (redundant)" and the same connectors (`PCDU1-R-J01` ...). The tool also copies the links of the device. The IDs of the copied links end in `-R`.

The button is not available for a device that is a redundant copy or that has one.

A copied link needs a free connector of the correct type at the other end. In `first-steps`, `RW1` has one power connector, and a link uses it. Thus the copy of `PCDU1` copies no link. The message tells you so:

```
Created PCDU1-R and mirrored its interfaces (names end in -R). 1 interface(s) could not be mirrored (no free connector): IF-001.
```

Then copy `RW1`. The link `IF-001-R` then connects `PCDU1-R` and `RW1-R`.

The device at the other end can have a free connector but no twin. Then the copied link goes to this **nominal** device. That link connects the two chains, and the tool shows a warning ([section 2](#2-fix-a-link-between-the-two-chains)).

## 2. Fix a link between the two chains

This warning is the usual result when you copy devices one after the other. In `first-steps`, copy `PCDU1`, then `RW1`, then `OBC1`. The **Problems** tab (right panel) then shows:

```
IF-002-R connects the nominal chain to the redundant chain
```

The card tells you that one failure could have an effect on both chains. It has the buttons **Show**, **Waive…** and **Connect to a redundant copy of OBC1**.

1. If the link between the chains is not wanted, press **Connect to a redundant copy of OBC1**. The nominal end moves to the twin `OBC1-R`. Both ends are then on the redundant chain, and the warning goes away.
2. If the link between the chains is wanted, press **Waive…**. Write a reason of 10 or more characters. The report keeps the reason.

A waiver applies to the finding that it was made for. If the text of the finding changes later, the waiver does not apply, and the card tells you so (since 1.11; [read and fix problems](read-and-fix-problems.md#common-mistakes)).

After the fix, the project has six devices and four links. Save with Ctrl+S. Then type on the command line (`red2` is the folder that you made with `harness-design-studio new red2 --template first-steps`):

```
harness-design-studio generate red2
```

```
4 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
4 interfaces and 12 wires checked: 0 error(s)
```

`harness-design-studio drc red2` writes the full design rule report. It does not list a `cross-strap` warning.

You can also make a link by hand:

1. Choose **Edit > Connect with an interface type…**, or the arrow next to **Connect**.
2. Select the type.
3. Click `OBC1-R`, then `RW1-R`.

The link gets the chain of the first device that you click. Here, its **Chain** is *redundant*.

## 3. Zones and lanes

- The zone of a device is **the lane where you put it**. To change the zone, drag the device into another lane. In the **Inspector**, the field **Zone (set by where you place the device)** is read-only.
- To add a lane, choose **Edit > Add zone…** and type a **Zone name**. The tool refuses a name that is already used.
- A blank project and `first-steps` have the lanes `panel-A` and `panel-B`.
- Zones are important when the tool makes harnesses. A new project groups the links by group of device connectors (`per_connector_group`). `first-steps` groups them by pair of device connectors (`per_connector_pair`). The setting `per_zone_pair` groups the links between the same two zones. Refer to [generate harnesses](generate-harnesses.md#how-links-become-harnesses).

## Common mistakes

- **A "cross-strap" warning that you did not expect.** You copied one device and not the device at the other end of its link. Copy both, then use the fix button.
- **The copy button is not available.** The device is a redundant copy, or it has one (`PCDU1-R` exists), or the project is read-only. Refer to [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).
- **A harness mixes the two chains.** The default rules do not let this occur (`forbid_nominal_with_redundant` in `config/segregation.json`). Refer to [`CONFIG.md`](../CONFIG.md).

Next: [use the library](use-the-library.md), [generate harnesses](generate-harnesses.md), [read and fix problems](read-and-fix-problems.md)
