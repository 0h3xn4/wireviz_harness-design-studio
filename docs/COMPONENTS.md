# Components

This page lists each module of Harness Design Studio (`src/hds`): its layer, its purpose, its inputs and outputs, the modules it imports and the requirements that name it. `tools/components.py` makes this page from the code and from [the requirement trace](TRACEABILITY.md). Do not edit the page by hand: change the code or the trace, then type `python tools/components.py`. A test fails when the page is not current.

## Contents

- [The layers](#the-layers)
- [The modules](#the-modules)
- [Requirements and components](#requirements-and-components)

## The layers

A module imports only from its own layer entry and from lower layers. `tests/test_architecture.py` checks this. WireViz (`src/wireviz`) is below all layers. The command line may read the package `hds.gui` (a text, and the Workbench when the command `gui` starts it).

| Layer | Name | Modules |
| --- | --- | --- |
| 0 | names | `hds.file_names`, `hds.newer_files` |
| 1 | pictures | `hds.block_icons` |
| 2 | colours | `hds.colours` |
| 3 | files | `hds.files`, `hds.pin_rows`, `hds.vocabulary`, `hds.signal_names`, `hds.pin_words`, `hds.manual`, `hds.truetype` |
| 4 | base | `hds`, `hds.meta`, `hds.config`, `hds.pins`, `hds.git_show`, `hds.git_author`, `hds.sexpr`, `hds.odf_read`, `hds.pin_face`, `hds.pdf_fonts`, `hds.dot_names`, `hds.dot_output` |
| 5 | yaml words | `hds.yaml_words` |
| 6 | drawn texts | `hds.drawn_texts` |
| 7 | reqs | `hds.reqs` |
| 8 | give way | `hds.give_way` |
| 9 | thread output | `hds.thread_output` |
| 10 | dot limit | `hds.dot_limit` |
| 11 | adapter | `hds.adapter` |
| 12 | provenance | `hds.provenance` |
| 13 | pigtail | `hds.pigtail` |
| 14 | sides | `hds.harness_sides` |
| 15 | family gaps | `hds.family_gaps` |
| 16 | model | `hds.blocks` |
| 17 | numbers | `hds.field_numbers` |
| 18 | inline | `hds.inline` |
| 19 | workmanship | `hds.workmanship` |
| 20 | print sheet | `hds.print_sheet` |
| 21 | core | `hds.yaml_writer`, `hds.drc`, `hds.diff`, `hds.pin_matrix`, `hds.budget` |
| 22 | change register | `hds.change_register` |
| 23 | plan | `hds.ods` |
| 24 | io | `hds.wires_io`, `hds.schema`, `hds.library`, `hds.example_copy`, `hds.clipboard`, `hds.block_outputs`, `hds.types_edit` |
| 25 | standards | `hds.standards` |
| 26 | overview | `hds.overview` |
| 27 | plan changes | `hds.block_changes` |
| 28 | rename | `hds.project_rename` |
| 29 | users | `hds.library_users` |
| 30 | edit | `hds.block_edit` |
| 31 | import | `hds.block_import` |
| 32 | verify | `hds.verify_icd` |
| 33 | project | `hds.connection_list`, `hds.project_status` |
| 34 | bench | `hds.mate_sheet` |
| 35 | free | `hds.free_pins` |
| 36 | to fill in | `hds.open_values` |
| 37 | signals | `hds.signal_rows` |
| 38 | part uses | `hds.part_uses` |
| 39 | device pins | `hds.device_pins` |
| 40 | interfaces | `hds.interfaces` |
| 41 | changes | `hds.interface_changes` |
| 42 | project diff | `hds.project_diff` |
| 43 | diagram | `hds.block_verify` |
| 44 | boundary | `hds.block_boundary` |
| 45 | link pins | `hds.link_pins` |
| 46 | highlight | `hds.block_highlight` |
| 47 | trace | `hds.trace` |
| 48 | project parts | `hds.project_parts` |
| 49 | part replace | `hds.part_replace` |
| 50 | signal rename | `hds.signal_rename` |
| 51 | tie | `hds.block_tie` |
| 52 | connect | `hds.block_harness` |
| 53 | propose | `hds.proposal` |
| 54 | ports | `hds.block_ports` |
| 55 | report | `hds.project_report` |
| 56 | import | `hds.tool_import` |
| 57 | harness sheet | `hds.harness_pdf` |
| 58 | overview pdf | `hds.overview_pdf` |
| 59 | export | `hds.export` |
| 60 | project export | `hds.project_export` |
| 61 | cli | `hds.cli` |
| 62 | gui | `hds.gui` |

## The modules

The column *Imports* lists the modules of hds and of WireViz that the module imports.

| Module | Layer | Purpose | Inputs | Outputs | Imports | Requirements |
| --- | --- | --- | --- | --- | --- | --- |
| `hds` | 4 | Harness Design Studio on the WireViz core. | — | The version | — | R-CREDIT-06 |
| `hds.adapter` | 11 | The one way into a harness: `wireviz.parse()` gives the real WireViz `Harness`, and this module puts the sidecar (`hds.meta`) and the team values (`hds.config`) next to it in one read-only view for the rules and the harness plan. | A WireViz `.yml` file or dict, the sidecar, the config folder | `HarnessView`: the WireViz `Harness` with the sidecar and the config, read only | `hds.config`, `hds.dot_limit`, `hds.meta`, `hds.thread_output`, `hds.vocabulary`, `hds.yaml_words`, `wireviz.DataClasses`, `wireviz.Harness`, `wireviz.wireviz`, `wireviz.wv_colors` | R-CORE-01, R-CORE-21, R-FILE-01, R-FILE-04, R-FILE-06, R-PERF-01, R-CFG-05, R-CORE-31, R-CORE-41, R-CORE-44, R-CORE-45, R-VER-02, R-BUD-07, R-BUD-08, R-UX-05, R-AIT-01, R-AIT-04, R-TPLFIX-86, R-SJ-02, R-DOCF-05, R-YAML-03, R-YAML-04, R-CHKF-01, R-CHKF-02, R-CHKF-03, R-PERF-26, R-DOT-01, R-DOT-04, R-PERF-38, R-PERF-69, R-E2EC-05, R-E2EC-06, R-PERF-131, R-VAL1-03, R-V645F4-01, R-V645F4-02 |
| `hds.block_boundary` | 44 | The links that cross the boundary of a subsystem of the block diagram (roadmap R170): the interfaces between the team inside a subsystem and the teams outside it, the ICD that the two agree on. | The block diagram, a subsystem, the harnesses of its folder checked against the diagram | The links with one block inside the subsystem and one outside, with who builds them (the ICD between the teams, R170): text, `.csv`, `.ods`, JSON | `hds.block_outputs`, `hds.block_verify`, `hds.blocks`, `hds.connection_list`, `hds.files`, `hds.ods` | R-BOUND-01, R-BOUND-02, R-BOUND-03, R-BOUND-04, R-BOUND-05, R-CHKF-15, R-CHKF-16, R-CHKF-17, R-PERF-20, R-VISF-54 |
| `hds.block_changes` | 27 | The changes of the block diagram of a project since a Git revision (`blocks diff DIR --since REV`, roadmap R28), for a change request or a review board: "what changed in the plan since baseline v2". | The block diagram of a folder and a Git revision (local `git show`) | Subsystems, blocks and interfaces added, removed or changed since the revision; text, `.ods`; the marks of a drawing (`ChangeMarks`) | `hds.block_outputs`, `hds.blocks`, `hds.files`, `hds.git_show`, `hds.meta`, `hds.ods`, `hds.pin_rows` | R-BLK-30, R-BLK-31, R-BLK-32, R-BLK-33, R-BLK-34, R-FLD-07, R-FOLD-01, R-VIEW-10, R-VIEW-14, R-HF-89, R-HFF-35, R-HFF-57, R-PRJDIFF-03 |
| `hds.block_edit` | 30 | The edits of the block diagram editor of the Workbench (`hds.gui.block_editor`) that need the geometry of the drawing: new blocks and frames, drag and drop into a frame, resize, align, spread, same size, snap to the grid. | The block diagram (`Diagram`); an edit of the canvas (drop, resize, align, new item) | The edited `Diagram` with a place for each block and frame | `hds.block_edit.base`, `hds.block_edit.copies`, `hds.block_edit.folding`, `hds.block_edit.links`, `hds.block_edit.many_edits`, `hds.block_edit.merging`, `hds.block_edit.pasting`, `hds.block_edit.placing` | — |
| `hds.block_edit.base` | 30 | The geometry of the block diagram editor: the grid and the sizes, snap to the grid, the place of every block and frame (`placed`), the frame under a point (`frame_at`), the frames grown round what they hold (`fit_frames`), drag and drop (`drop`), the arrow keys (`nudge`), the reading order of the Tab key (`reading_order`, `next_in_order`), resize, and the overlap and bounds of boxes. | The block diagram, a point, a moved or resized item, a key | Snapped places, the frame under a point, frames grown, a drop, a nudge, the reading order | `hds.block_outputs`, `hds.blocks`, `hds.vocabulary` | R-PERF-72 |
| `hds.block_edit.copies` | 30 | Redundant copies of a block (roadmap R38: `copy_names`, `add_copies`, a free place next to it, `free_place`), a new block on a free place (WALK-02: `add_block_beside`) and a subsystem inserted from another `system.blocks.yaml` (roadmap R39: `insertion`, `Insertion`, `pin_devices`, `insert_subsystem`). | The block diagram, a block and its kept links; another `system.blocks.yaml` subsystem | The copies with their names; what an insert adds and the diagram with it | `hds.block_edit.base`, `hds.block_edit.links`, `hds.block_outputs`, `hds.blocks` | R-WALK-02, R-WALK-20, R-E2EB-06 |
| `hds.block_edit.folding` | 30 | Folded subsystems (roadmap R59): fold and unfold a frame (`fold`, `unfold`, `unfold_for`, `unfold_into`), the folded frames that hold an item (`folded_holders`, `is_folded`) and what a fold hides (`hidden`). | The block diagram, a subsystem | The diagram with the subsystem folded or unfolded; what a fold hides | `hds.block_edit.base`, `hds.block_outputs`, `hds.blocks` | — |
| `hds.block_edit.links` | 30 | The edits of the links: a new link and its free id (`add_link`, `free_link_id`), the links of a Cut (`cut_links`, `CutLinks`, `LinksBack`) and the bend points of a link (`add_bend`, `move_bend`, `remove_bend`, `straighten`). | The block diagram, the two ends of a new link, a Cut, a bend point | The diagram with the link added, the links of a Cut, the bend points edited | `hds.block_edit.base`, `hds.blocks` | — |
| `hds.block_edit.many_edits` | 30 | One change on several items of the block diagram at once (roadmap R69, `edit_many`): a type, a model, a subsystem, a requirement ID, a field or the notes, on each selected block or link that it fits. | The block diagram, the selected items, one change | The diagram with the change on each item it fits, and the items it does not fit | `hds.blocks` | — |
| `hds.block_edit.merging` | 30 | A change of the block diagram made here, put on a file that another program changed since (R175, CHKF-11). | Three texts of the block diagram: as read last, as edited, as on the disk now | The data of the file with both changes, or the item that both changed (a conflict) | — | R-CHKF-11 |
| `hds.block_edit.pasting` | 30 | Where a paste goes (`paste_offset`: on no block) and the Paste after a Cut (roadmap R87, `paste_cut`): a move, with the cut links back on the blocks that are still there. | The block diagram, the pasted or cut items | The offset of a paste on no block; the diagram after a Paste of cut items | `hds.block_edit.base`, `hds.block_edit.folding`, `hds.block_edit.links`, `hds.blocks` | — |
| `hds.block_edit.placing` | 30 | New blocks and frames (`add_block`, `add_linked_block`, `add_subsystem`) and the edits that only move or resize the selection (roadmap R58: `align`, `spread`, `same_size`). | The block diagram, a new block or frame, the selection | The diagram with the new item, or the selection aligned, spread or the same size | `hds.block_edit.base`, `hds.block_edit.links`, `hds.block_outputs`, `hds.blocks` | — |
| `hds.block_harness` | 52 | A new harness from interfaces of the block diagram ("connect the dots", roadmap R26). | Interfaces of the block diagram, the connector library, the model | A new harness document with only the end connectors and harness.implements | `hds.adapter`, `hds.block_verify`, `hds.blocks`, `hds.config`, `hds.file_names`, `hds.harness_sides`, `hds.library`, `hds.meta`, `hds.pins`, `hds.yaml_writer` | R-DOC-08, R-BLK-26, R-PORT-02, R-HF-19, R-NEWH-01, R-NEWH-02, R-NEWH-03, R-NEWH-04, R-HF-88, R-BLD-44, R-DOCF-11, R-PROP-01, R-PROP-02, R-PROP-03, R-PROP-04, R-PROP-10, R-PROP-15, R-E2EB-04, R-E2EB-05, R-V645F4-08, R-V645B-01, R-V645B-03, R-V645B-04 |
| `hds.block_highlight` | 46 | Highlight of the block diagram (roadmap R57, R140): which items of the block diagram stay as they are while the rest is drawn faint, on the System tab and in a picture of the highlight. | The block diagram, a highlight (`blocks export --highlight WHAT` or the Highlight menu), the harnesses checked against the diagram | The items that a highlight keeps as they are and their counts (R57); the links not built yet; the name, file name part and legend of a picture of a highlight (R140) | `hds.block_boundary`, `hds.block_outputs`, `hds.block_verify`, `hds.blocks`, `hds.vocabulary` | R-VIEW-16, R-VIEW-17, R-VIEW-19, R-HFF-76, R-HFF-77, R-HFF-78, R-HFF-79, R-HFF-81, R-HFF-82, R-HFF-83, R-DOCF-03, R-VIEW-24, R-VIEW-25, R-VIEW-26, R-BOUND-06, R-BOUND-07, R-CHKF-18 |
| `hds.block_icons` | 1 | The pictures of the block types of the block diagram (roadmap R36, 5.3 REQ-GUI-20): a block type of `config/types.json` may carry `icon`, and each of its blocks then shows the picture in front of its name, in the editor, on the System tab and in `blocks export` (SVG and PNG). | A picture name of `config/types.json`; a team SVG file in `config/icons/` | `Picture`: the polylines of a block type picture, or why it cannot be used | — | R-BLK-80, R-BLK-82, R-BLK-83 |
| `hds.block_import` | 31 | Read back a block list that was changed in a spreadsheet (roadmap R62): Diagram > Import list… and `blocks import-list FILE [DIR]`. | The block diagram; a list of Export list changed in a spreadsheet (`.ods`, `.csv`) | The diagram after the import and the list of its changes (nothing is written) | `hds.block_changes`, `hds.block_edit`, `hds.block_outputs`, `hds.blocks`, `hds.field_numbers`, `hds.odf_read`, `hds.project_rename`, `hds.vocabulary` | R-BLIST-01, R-BLIST-02, R-BLIST-03, R-BLIST-04, R-BLIST-05, R-BLIST-06, R-BLIST-07, R-HF-52, R-HF-53, R-HF-54, R-HF-55, R-HF-83, R-HFF-04, R-HFF-35 |
| `hds.block_outputs` | 24 | The outputs of the block diagram of a project (`hds.blocks`): the drawing as SVG and PNG, and the list of blocks and interfaces as text, `.csv`, `.ods` or JSON. | The block diagram (`Diagram`) | The drawing (SVG, PNG, a PDF page) and the list of blocks and interfaces (text, CSV, `.ods`, JSON) | `hds.block_outputs.base`, `hds.block_outputs.jumps`, `hds.block_outputs.labels`, `hds.block_outputs.lanes`, `hds.block_outputs.lists`, `hds.block_outputs.pdf_writer`, `hds.block_outputs.picture`, `hds.block_outputs.placement`, `hds.block_outputs.render`, `hds.block_outputs.router` | — |
| `hds.block_outputs.base` | 24 | The look and the shapes of the block diagram drawing: colours, line styles, sizes, the shape classes and the size of a block. | A block, its types | The look, the shape classes, the size of a block, the width of a text | `hds.block_icons`, `hds.blocks`, `hds.vocabulary` | R-VISG-34, R-HFF-35, R-VISH-40, R-HFF-76, R-HFF-81, R-PATH-05, R-PERF-58 |
| `hds.block_outputs.jumps` | 24 | The jumps where two lines of the block diagram cross, and the runs of two lines that share a track. | The points of the lines | The jumps of crossing lines; shared tracks | `hds.block_outputs.base`, `hds.block_outputs.lanes`, `hds.block_outputs.placement`, `hds.block_outputs.router`, `hds.block_outputs.routes`, `hds.blocks` | R-PERF-44, R-PERF-47, R-PERF-58, R-PERF-154, R-VAL3-01, R-VAL3-02, R-VAL3-13 |
| `hds.block_outputs.label_cells` | 24 | The grid of cells through which the labels of the lines of the block diagram find what they keep off (`_Index`: the boxes taken and the runs of the lines by cell, LAG-01), its tests of many places of a label at once, and the trace of the label places of the last drawing (SPD-06), for `labels`. | The boxes taken and the runs of the lines | What a place of a line label covers or crosses; the trace of the last drawing | `hds.block_outputs.base`, `hds.block_outputs.jumps`, `hds.blocks` | — |
| `hds.block_outputs.labels` | 24 | Where the labels of the lines of the block diagram go, and the box connector names at the ends of a built line (R30). | The lines, the blocks, the link states | The shapes of the line labels and of the box connector names at the line ends | `hds.block_outputs.base`, `hds.block_outputs.label_cells`, `hds.blocks`, `hds.vocabulary` | R-VISH-41, R-VISH-42, R-PERF-43, R-PERF-44, R-PERF-47, R-PERF-58, R-PERF-90, R-PERF-140, R-PERF-141, R-V645V-07 |
| `hds.block_outputs.lanes` | 24 | The lanes beside the blocks that a right-angle line may take when no simple shape keeps it off them, and the search for the cheapest way along them (`_Grid`, used by the router). | The lanes beside the blocks and what a run along each costs | The cheapest way along the lanes for a right-angle line | `hds.block_outputs.base` | R-PERF-62 |
| `hds.block_outputs.lists` | 24 | The list of the blocks and interfaces of the block diagram as text, `.csv`, `.ods` or JSON, with the sheets of the own fields and their sums (R48, R60). | The block diagram (`Diagram`), its types | The list of blocks and interfaces (text, CSV, `.ods`, JSON), the field and sum sheets | `hds.blocks`, `hds.files`, `hds.ods` | R-BOUND-05 |
| `hds.block_outputs.pdf_writer` | 24 | The block diagram on one landscape PDF page for a review (R63), `write_drawing`, which writes the drawing as SVG, PNG or PDF by the suffix of the file, and `pdf_document`, a PDF of several pages with pictures and text (the harness drawing for print of `hds.harness_pdf`, R91; the connection overview of `hds.overview_pdf`, one `drawing_page` per harness, R102). | The drawing; the title data of the page; pages of pictures and text | A one-page PDF file; the drawing file by its suffix (SVG, PNG, PDF); a PDF of pages | `hds`, `hds.block_outputs.base`, `hds.block_outputs.picture`, `hds.block_outputs.render`, `hds.blocks`, `hds.files`, `hds.git_show`, `hds.pdf_fonts` | R-OVW-06, R-VISG-34, R-VIEW-18, R-PDF-15, R-VISF-07, R-HFF-36, R-HFF-76, R-PATH-06, R-CREDIT-06, R-CREDIT-07, R-VIS10-41, R-VAL2-04 |
| `hds.block_outputs.picture` | 24 | The block diagram as a list of shapes (`drawing`): frames, blocks, lines, labels, the change marks (R73), what a highlight leaves out drawn faint (R140) and the legend. | The block diagram; link states, change marks | The drawing as a list of shapes, with the legend | `hds.block_icons`, `hds.block_outputs.base`, `hds.block_outputs.jumps`, `hds.block_outputs.labels`, `hds.block_outputs.placement`, `hds.block_outputs.routes`, `hds.blocks`, `hds.vocabulary` | R-HF-89, R-HFF-35, R-VISH-40, R-HFF-81, R-CHKF-18, R-PERF-89, R-PERF-90, R-VAL3-02, R-V645V-07 |
| `hds.block_outputs.placement` | 24 | Where the blocks and frames of the block diagram go: the places of the file or `auto_layout`, the view of one subsystem with its partners (R29) and the folded subsystems (R59). | The block diagram (`Diagram`) | The places of blocks and frames; the view of one subsystem; folded subsystems | `hds.block_outputs.base`, `hds.blocks` | — |
| `hds.block_outputs.render` | 24 | The shapes of the block diagram drawn as SVG (`svg`) and as PNG (`png`, `raster`). | The shapes of the drawing | SVG text; a PNG picture | `hds.block_outputs.base`, `hds.block_outputs.picture`, `hds.block_outputs.placement`, `hds.blocks` | — |
| `hds.block_outputs.router` | 24 | The shapes and the lane search of a right-angle line around the blocks (`_Router`), which `routes._lines` uses for each line, and the quick lines of a moved block (`quick_lines`). | The blocks, frame names and lines near a right-angle line | The shapes and lane search of one right-angle line; quick lines of a moved block | `hds.block_outputs.base`, `hds.block_outputs.lanes`, `hds.blocks` | R-PERF-44, R-PERF-58, R-PERF-60, R-PERF-62, R-PERF-125, R-VAL3-01 |
| `hds.block_outputs.routes` | 24 | The lines of the block diagram between their blocks (`_lines`): straight, or at right angles around the blocks (`lines: right-angle`, R254), made so that a moved block leaves the lines away from it where they were. | The block diagram and its places | The points of each line (straight or right-angle), steady when a block moves | `hds.block_outputs.base`, `hds.block_outputs.lanes`, `hds.block_outputs.router`, `hds.blocks` | R-LINE-11, R-LINE-12, R-LINE-13, R-LINE-14, R-LINE-15, R-LINE-16, R-LINE-17, R-LINE-18, R-LINE-19, R-PERF-154, R-VAL3-13 |
| `hds.block_ports` | 54 | The ports of the blocks of a block diagram: the box connectors that the links fit into. | The block diagram, the connector library, the harnesses against the diagram | The ports of each block and the port pairs that fit a link | `hds.block_harness`, `hds.block_verify`, `hds.blocks`, `hds.library`, `hds.meta` | R-BLK-68, R-BLK-70, R-PORT-02, R-HF-39, R-HF-73, R-HF-97, R-PERF-155 |
| `hds.block_tie` | 51 | Tie harnesses to their planned interfaces by id (roadmap R54, HF2-10). | The block diagram, the harnesses of its folder tied to it by interface name | The `harness.implements` ids to write into their sidecars (a plan; the list first) | `hds.adapter`, `hds.block_verify`, `hds.blocks`, `hds.drc`, `hds.inline`, `hds.interfaces`, `hds.meta`, `hds.project_rename`, `hds.types_edit`, `hds.yaml_writer` | R-HF-40, R-HF-41, R-HF-42, R-PERF-153, R-RECD-01, R-V645R-03 |
| `hds.block_verify` | 43 | The harnesses of a project against its planned block diagram (`blocks verify [DIR]`). | The block diagram, the harnesses of its project folder (`HarnessView`) | Per planned interface and model: done, open or problem; findings (text, JSON) | `hds.adapter`, `hds.block_outputs`, `hds.blocks`, `hds.config`, `hds.connection_list`, `hds.drc`, `hds.inline`, `hds.interfaces`, `hds.project_status`, `hds.signal_names` | R-BLK-18, R-BLK-23, R-BLK-24, R-RPT-03, R-BLK-50, R-BLK-51, R-BLK-52, R-BLK-54, R-PRJ-33, R-VIS-16, R-RED-14, R-RED-15, R-PERF-03, R-PERF-05, R-HF-80, R-HF-81, R-LINE-03, R-LINE-04, R-LINE-05, R-LINE-06, R-HF-63, R-HF-54, R-HF-73, R-BOXC-01, R-BOXC-06, R-TRACE-10, R-HF-97, R-HFF-70, R-DOCF-26, R-VIEW-24, R-BOUND-02, R-CHKF-16, R-LINK-01, R-LINK-03, R-PERF-44, R-PERF-50, R-PERF-72, R-PERF-70, R-PERF-153, R-PERF-166, R-V645V-06 |
| `hds.blocks` | 16 | The system block diagram of a project: blocks, subsystems and typed interfaces between blocks. | The block diagram file `system.blocks.yaml` of a project; an edit; the library devices | `Diagram` (blocks, subsystems, interfaces), its problems; the written file | `hds.blocks.base`, `hds.blocks.files`, `hds.blocks.items`, `hds.blocks.model`, `hds.blocks.problems` | — |
| `hds.blocks.base` | 16 | The words of the block diagram file (`FILE_NAME`, the keys, the line styles, the shipped types), its error (`BlocksError`) and the reading of single values: names, requirement IDs (`read_reqs`) and own fields (`read_fields`, `field_value`, `number_text`). | A value of the block diagram file | The words and keys of the file, `BlocksError`; a name, requirement IDs, own fields read | `hds.meta`, `hds.newer_files`, `hds.vocabulary` | R-YAML-02, R-UPG-10 |
| `hds.blocks.files` | 16 | The block diagram file of a project: where it is (`blocks_path`), the types of its config folder (`project_types`), reading it (`load_blocks`, `blocks_from_text`, `find_blocks`) and writing it (`dump_blocks`, `save_blocks`: the same diagram always gives the same text; `blocks_text` keeps the comment lines at the top of the file, CHK-B04). | The block diagram file `system.blocks.yaml`, the config folder of the project | `Diagram` with the types of the project; the written file (same diagram, same text) | `hds.blocks.base`, `hds.blocks.model`, `hds.files`, `hds.meta`, `hds.vocabulary` | R-GAPF-13, R-PERF-44, R-PERF-49, R-PERF-121 |
| `hds.blocks.items` | 16 | The items of the block diagram, each read from and written to its part of the file: `Box` (a place on the canvas), `Subsystem`, `Block` and `Interface`; and what the check and the sums give: `Problem` and `FieldSum`. | A block, subsystem or interface of the file | `Box`, `Subsystem`, `Block`, `Interface` (read and written); `Problem`, `FieldSum` | `hds.blocks.base`, `hds.vocabulary` | — |
| `hds.blocks.model` | 16 | The block diagram of a project (`Diagram`): read from the file data, each edit as a new diagram, and the check. | The parsed file data; an edit | `Diagram`: a new diagram for each edit, its problems | `hds.blocks.base`, `hds.blocks.items`, `hds.blocks.problems`, `hds.blocks.structure` | R-PERF-72, R-CHKI-07, R-RECD-01 |
| `hds.blocks.problems` | 16 | The parts of the check of a block diagram (`Diagram.check`): each finds one kind of problem (subsystems, blocks, interfaces, library devices, open points, unknown types, pictures, requirement IDs, own fields) in the data of the diagram; and why a link of two flight blocks needs no harness (`no_common_model_text`). | The data of a diagram, the library devices, the known requirement IDs | The problems of each kind (errors and warnings) that `Diagram.check` gives | `hds.block_icons`, `hds.blocks.base`, `hds.blocks.items`, `hds.blocks.structure`, `hds.reqs`, `hds.vocabulary` | R-DOCF-45, R-UPG-15, R-VAL3-03, R-VAL3-13 |
| `hds.blocks.structure` | 16 | The data of the block diagram and what can be asked of it (`_Structure`, the base of `Diagram`): the file data written, an item looked up, the path and fold of a subsystem, the models a link needs, the redundant pairs, the own fields and their sums. | The blocks, subsystems and interfaces of a diagram, its types | The file data; an item looked up, the path and fold of a subsystem, models, field sums | `hds.blocks.base`, `hds.blocks.items`, `hds.vocabulary` | R-PERF-61, R-PERF-72, R-PERF-155 |
| `hds.budget` | 21 | The mass and length budget of a harness (roadmap R21), from the WireViz harness, the sidecar and the reviewed `config/parts.json`. | `HarnessView` and the masses of `config/parts.json` | `Budget`: length per gauge and per cable, mass lines and the total (`to fill in` gaps) | `hds.adapter`, `hds.config`, `hds.pin_rows` | R-BUD-02, R-BUD-03, R-BUD-04, R-BUD-08, R-BUD-09, R-VAL1-11 |
| `hds.change_register` | 22 | The change register of a harness (roadmap R110): the rows of the sidecar list `changes` (`hds.meta.Change`: version, date, by, text, the WireViz revision it belongs to, the sheets), the version of a new row, and the text that *Suggest from Git…* proposes for it. | The sidecar change register; the harness now and at a Git revision | The next version of the team pattern; the rows of the window; a suggested change text; a row added to the sidecar (`changes --add`) | `hds.adapter`, `hds.config`, `hds.diff`, `hds.meta`, `hds.yaml_writer` | R-CHG-02, R-CHG-08, R-CHG-13, R-CHG-14, R-CHG-15, R-CHG-17, R-HFF-21, R-HFF-22, R-HFF-42, R-HFF-43, R-HFF-44, R-PRJDIFF-04, R-KIND48-03 |
| `hds.cli` | 61 | The command line `harness-design-studio` (short alias: `hds`). | Command line arguments, the command modules | The parser, the run of a command: its errors as text and exit code | `hds`, `hds.adapter`, `hds.cli.base`, `hds.cli.blocks_commands`, `hds.cli.changes_commands`, `hds.cli.config_commands`, `hds.cli.harness_commands`, `hds.cli.import_commands`, `hds.cli.library_commands`, `hds.cli.parts_commands`, `hds.cli.signal_commands`, `hds.cli.types_commands`, `hds.cli.wires_commands`, `hds.export`, `hds.gui`, `hds.gui.app`, `hds.tool_import`, `wireviz` | R-TPLFIX-56, R-SIGREN-06, R-WALK-16 |
| `hds.cli.__main__` | 61 | `python -m hds.cli`: the command line, as `harness-design-studio`. | Command line arguments | `python -m hds.cli`: the exit code of `main` | `hds.cli` | R-ARCH-18 |
| `hds.cli.base` | 61 | What every command of the command line shares: the exit codes, the output and the checks of its arguments. | The arguments of a command | The exit codes, text out, checked files | — | R-HF-84 |
| `hds.cli.blocks_base` | 61 | What the actions of the command `blocks` share (roadmap R183): the project folder, its block diagram, the harnesses of the folder against it, the note on a Workbench that holds the diagram open and the write of the files of a change as one step. | A project folder, its block diagram and harnesses | What the actions of blocks share: the diagram, the verification, files written as one | `hds.block_verify`, `hds.blocks`, `hds.cli.base`, `hds.connection_list`, `hds.files` | R-ARCH-77 |
| `hds.cli.blocks_commands` | 61 | The command `blocks` (the block diagram of a project folder): its parser, `check`, `list`, `verify` and `diff`; `export` is in `blocks_drawing`, `rename`, `import-list` and `new-harness` are in `blocks_edits`, `propose` is in `blocks_propose` (R222), and what they share is in `blocks_base` (roadmap R183). | The block diagram of a project folder, its harnesses | The parser of blocks; blocks check, list, verify, diff | `hds.block_boundary`, `hds.block_changes`, `hds.block_outputs`, `hds.block_tie`, `hds.block_verify`, `hds.blocks`, `hds.cli.base`, `hds.cli.blocks_base`, `hds.cli.blocks_drawing`, `hds.cli.blocks_edits`, `hds.cli.blocks_propose`, `hds.config`, `hds.connection_list`, `hds.library`, `hds.project_rename`, `hds.reqs`, `hds.yaml_words` | R-ARCH-77, R-VIEW-20, R-VIEW-21, R-HF-89, R-HF-98, R-HFF-04, R-HFF-35, R-HFF-76, R-HFF-77, R-HFF-78, R-HFF-82, R-DOCF-03, R-DOCF-07, R-DOCF-24, R-DOCF-44, R-VIEW-25, R-VIEW-27, R-VIEW-28, R-GAPF-12, R-YAML-02, R-BOUND-03, R-BOUND-04, R-BOUND-07, R-CHKF-16, R-CHKF-02, R-CHKF-12, R-PERF-20, R-PROP-05, R-UPG-15, R-E2ED-07 |
| `hds.cli.blocks_drawing` | 61 | `blocks export` (roadmap R183, from `blocks_commands`): the drawings of the block diagram as SVG, PNG or a PDF page, of the whole diagram or of a subsystem, with the changes since a Git revision marked or a highlight drawn, and the options of the action. | The block diagram, a Git revision, a highlight | blocks export: SVG, PNG, the PDF page | `hds.block_changes`, `hds.block_highlight`, `hds.block_outputs`, `hds.blocks`, `hds.cli.base`, `hds.cli.blocks_base` | R-ARCH-77, R-ARCH-83, R-VAL3-01 |
| `hds.cli.blocks_edits` | 61 | The actions of the command `blocks` that change the project (roadmap R183, from `blocks_commands`): `rename` (with the sidecars that name the block), `import-list` (a list of Export list read back) and `new-harness` (new harness files, never over a file). | The block diagram, a list file, the sidecars and library of the folder | blocks rename, import-list, new-harness: the files written | `hds.block_harness`, `hds.block_import`, `hds.block_verify`, `hds.blocks`, `hds.cli.base`, `hds.cli.blocks_base`, `hds.connection_list`, `hds.files`, `hds.project_rename` | R-ARCH-77 |
| `hds.cli.blocks_propose` | 61 | `blocks propose` (roadmap R222): which links of the block diagram go together into one harness, for the goals given in their order; with --create, the proposed harnesses are written as `blocks new-harness` writes them (end connectors and sidecar fields, no wire, never over a file). | The block diagram, the harnesses, library and config of the folder, the goals | blocks propose: the proposal as text or JSON; with --create the files written | `hds.block_harness`, `hds.blocks`, `hds.cli.base`, `hds.cli.blocks_base`, `hds.connection_list`, `hds.newer_files`, `hds.proposal` | R-PROP-05, R-PROP-13, R-PROP-14, R-PROP-19, R-PROP-23, R-PROP-26, R-UPG-14 |
| `hds.cli.changes_commands` | 61 | The command `changes`: the change register of a harness from the command line (roadmap R122), the same register as Design > Change register… (`hds.change_register`). | A harness file, its sidecar change register, a Git revision | changes: the register listed (text, JSON), a row added (sidecar only), a suggested text | `hds.adapter`, `hds.change_register`, `hds.cli.base`, `hds.config`, `hds.files`, `hds.git_show`, `hds.meta`, `hds.odf_read`, `hds.ods`, `hds.yaml_writer` | R-CHG-11, R-CHG-12, R-CHG-13, R-CHG-16, R-CHG-17, R-CHG-18, R-HFF-21, R-HFF-43, R-HFF-44, R-HFF-52 |
| `hds.cli.config_commands` | 61 | The commands on the config folder: config (make a folder, apply a profile, add a family pattern, set or unset a key) and import-parts (merge a parts list into parts.json). | A config folder, a profile name, a parts list | config, import-parts: the config files written or changed, text | `hds.cli.base`, `hds.config`, `hds.drc.parts`, `hds.family_gaps`, `hds.reqs` | R-MAT-02, R-TPLFIX-46, R-TPLFIX-56, R-HFF-06, R-HFF-07, R-REV-01, R-DP47-01, R-KIND48-02 |
| `hds.cli.harness_base` | 61 | What the commands on one harness file share (roadmap R183): the config folder of a harness, the harness read through `hds.adapter` with its sidecar and config, and the lines that name the config files it used. | A harness file, its sidecar, the config folder | What the harness commands share: the harness read, the config files it used | `hds.adapter`, `hds.cli.base`, `hds.config` | R-ARCH-79 |
| `hds.cli.harness_commands` | 61 | The commands on one harness file: render, drc, plan, export, schema, diff and verify (config and import-parts are in `config_commands`, rename-connector in `signal_commands`). | A harness file, its sidecar, the config folder | render, drc, plan, schema, diff, verify: files, text | `hds.adapter`, `hds.block_verify`, `hds.cli.base`, `hds.cli.harness_base`, `hds.cli.harness_export`, `hds.config`, `hds.diff`, `hds.drc`, `hds.export`, `hds.odf_read`, `hds.ods`, `hds.open_values`, `hds.project_diff`, `hds.project_status`, `hds.schema`, `hds.verify_icd` | R-ARCH-79, R-OVW-07, R-TPLFIX-85, R-HF-84, R-HF-85, R-PEXP-01, R-PEXP-03, R-PEXP-05, R-PDF-13, R-PDF-16, R-CLBL-15, R-VISF-07, R-VISG-23, R-HF-95, R-HFF-24, R-HFF-36, R-HFF-53, R-HFF-54, R-DOCF-07, R-FILL-06, R-RETEST-05, R-RETEST-06, R-RETEST-11, R-RETEST-12, R-RETEST-13, R-RETEST-14, R-PRJDIFF-07, R-PERF-14, R-PERF-16, R-PERF-17, R-PERF-21, R-CHKG-06, R-CHKG-07 |
| `hds.cli.harness_export` | 61 | The command `export` (roadmap R183, from `harness_commands`): the diagram, BOM, harness plan, rule report and provenance of a harness in one go, the PDF for the cable maker, the overview PDF and the label list; `--check`, `--project` and `--release`, and the options of the command. | A harness file or a project folder, its sidecars, the config folder | export: diagram, BOM, plan, rule report, provenance, PDFs, label list; --check | `hds.adapter`, `hds.cli.base`, `hds.cli.harness_base`, `hds.drc`, `hds.export`, `hds.harness_pdf`, `hds.meta`, `hds.ods`, `hds.project_export`, `hds.project_status`, `hds.provenance` | R-ARCH-79, R-UPG-07, R-DOT-05, R-DOT-12, R-CHKH-02, R-CHKH-12, R-REV-01, R-PERF-132, R-PERF-161, R-V645S-05, R-V645S-06, R-V645U-01 |
| `hds.cli.import_commands` | 61 | The command `import-tool`: harness files of the tool format as WireViz harnesses. | Harness files and templates of the tool format | WireViz `.yml` files and sidecars; the summary of the import | `hds.cli.base`, `hds.meta`, `hds.tool_import` | — |
| `hds.cli.library_commands` | 61 | The command `library`: list, add, update, save and import the connectors, cables and devices of a connector library. | A library folder, harness files, device tables, KiCad netlists, templates | Library entries and devices; the lists of the library | `hds.cli.base`, `hds.config`, `hds.library`, `hds.library_users`, `hds.meta`, `hds.tool_import`, `hds.yaml_writer` | R-TPLFIX-42, R-LIB-83, R-YAML-05, R-WALK-17, R-PROP-25 |
| `hds.cli.parts_commands` | 61 | The command `parts`: the BOM step of a project (roadmap R99). | A project folder, a part number and the one that replaces it | The change list per harness; each changed harness written once with its `.bak` | `hds.cli.base`, `hds.connection_list`, `hds.part_replace`, `hds.part_uses` | R-BOMR-09, R-TPLFIX-40, R-HFF-05, R-HFF-71, R-PARTUSE-04, R-PARTUSE-05, R-PERF-19, R-REV-02 |
| `hds.cli.signal_commands` | 61 | The commands that rename a name that several harnesses share, with the list of places first: `rename-signal OLD NEW --project DIR` (roadmap R179) renames a signal in every harness of the folder (each pin label and wire label that is `OLD` as a whole, case and all; `hds.signal_rename`), and `rename-connector HARNESS OLD NEW` (roadmap R43) renames a connector and each `mates_connector` of the other sidecars that names it (`hds.project_rename`). | A project folder, a signal name and its new name; a harness and a connector name | rename-signal, rename-connector: the places first; the changed files written | `hds.cli.base`, `hds.files`, `hds.project_rename`, `hds.signal_rename`, `hds.yaml_writer` | R-SIGREN-01, R-SIGREN-06, R-PERF-18, R-CHKG-01, R-CHKG-04, R-CHKG-05 |
| `hds.cli.types_commands` | 61 | The commands `types` (the types of config/types.json) and `standard` (a config folder saved as a team standard). | config/types.json, the standards folder | The types listed, added, renamed or removed; standards saved and applied | `hds.block_icons`, `hds.cli.base`, `hds.proposal`, `hds.standards`, `hds.types_edit`, `hds.vocabulary` | R-PLAN-57, R-DRC-32, R-TPLFIX-51, R-BOXC-10, R-PIG-08, R-HFF-59, R-DOCF-07, R-PROP-17, R-PROP-21, R-PROP-25 |
| `hds.cli.wires_commands` | 61 | The command `wires`: the wire list of a harness, and the sheets of a project folder (the connection list, the bench sheets, the trace matrix, the interface changes and the parts list). | A harness file; a project folder | The wire list; the connection list, bench sheets, trace matrix, interface changes, parts list | `hds.block_verify`, `hds.cli.base`, `hds.config`, `hds.connection_list`, `hds.device_pins`, `hds.free_pins`, `hds.interface_changes`, `hds.interfaces`, `hds.link_pins`, `hds.mate_sheet`, `hds.ods`, `hds.project_parts`, `hds.signal_rows`, `hds.trace`, `hds.wires_io`, `hds.yaml_writer` | R-BOMR-04, R-HF-82, R-PIG-04, R-GAPF-26, R-SIG-09, R-SIG-10, R-NET-11, R-NET-12, R-CHKF-08, R-CHKF-09, R-CHKF-10, R-LINK-06, R-CHKH-10 |
| `hds.clipboard` | 24 | Copy and paste of connectors and cables as a clipboard text. | A document and the selected connectors and cables; a clipboard text | The clipboard text (`CLIPBOARD_MARK`, then YAML); the pasted objects with free names | `hds.adapter`, `hds.meta`, `hds.yaml_writer`, `wireviz.wv_helper` | R-CORE-24, R-CORE-25, R-ARCH-03, R-GUI-40, R-BUD-12 |
| `hds.colours` | 2 | The colour codes of WireViz with their hex values and names, read in one place. | The colour tables of WireViz (`wireviz.wv_colors`) | The hex value and the name of each colour code, read only | `wireviz.wv_colors` | R-ARCH-02 |
| `hds.config` | 4 | The optional `config/` folder: team values that the rules need and that no tool may invent. | The JSON files of the config folder; the edit of one key | `Config`; a new folder of placeholder files; the opt-in profile; the edited file | `hds.config.base`, `hds.config.edits`, `hds.config.labels`, `hds.config.library_config`, `hds.config.loading`, `hds.config.value_checks` | — |
| `hds.config.base` | 4 | The names of the config files and folders, `ConfigError`, the loaded files (`ConfigFile`, `Config`), the rule profiles (`PROFILE_SETTINGS`) and the readers of single values. | One value of a config file | The file names, `ConfigError`, `Config`, the rule profiles, a checked value | `hds.colours`, `hds.files`, `hds.vocabulary` | R-PLAN-53, R-DRC-28, R-TST-07, R-CHG-04, R-DOCF-02, R-DOCF-22, R-DOCF-49, R-YAML-03, R-REV-01, R-REV-02, R-E2EC-02, R-VAL1-01, R-VAL1-07, R-KIND48-01 |
| `hds.config.edits` | 4 | Config files written: `init_config`, the rule profiles (`write_profile`), the planned edit of one key (`plan_edits`, `config --set` and the Config window) and the JSON schema of the files. | The config folder; the edit of one key | A new folder of placeholder files; the opt-in profile; the edited file; the JSON schema | `hds.config.base`, `hds.config.loading`, `hds.config.value_checks`, `hds.files`, `hds.vocabulary` | R-HFF-07, R-REV-01, R-REC-01, R-REC-05, R-REC-08, R-V645R-01, R-V645R-06, R-DP47-01, R-DP47-02, R-DP47-03, R-KIND48-02 |
| `hds.config.labels` | 4 | The connector label (R100), the cover fields of the plan, the block names, the signal colour codes and dates of the config files. | The label format, cover fields and colour codes of the config; a connector | The connector label text, the cover texts, the signal colours | `hds.config.base` | R-PLAN-53, R-CHG-02 |
| `hds.config.library_config` | 4 | `config/library.json`: the folder of the connector library, its KiCad settings, the files of its entries and its JSON schema. | `config/library.json` | The library folder, its KiCad settings, the entry files, the JSON schema | `hds.config.base`, `hds.config.value_checks`, `hds.newer_files` | R-PERF-50, R-UPG-10 |
| `hds.config.loading` | 4 | The config folder read (`load_config`, the kind folders) and checked (`check_config`, `check_file`), and the readers of the team values that the rules, the plan and the Workbench use. | The JSON files of the config folder (and its kind folders) | `Config`; the problems of the files; the team values of the rules and the plan | `hds.config.base`, `hds.config.labels`, `hds.config.library_config`, `hds.config.value_checks`, `hds.newer_files`, `hds.pin_words`, `hds.signal_names`, `hds.vocabulary` | R-DOCF-02, R-REV-01, R-UPG-10, R-V645R-06, R-DP47-02, R-KIND48-01, R-KIND48-03 |
| `hds.config.value_checks` | 4 | The values each config file may hold (`CHECKS`, `LIBRARY_CHECKS`), the rating families of `parts.json`, the plan numbers, and the project types and kinds. | The keys and values of a config file | What each file may hold (`CHECKS`), family problems, plan numbers, project kinds | `hds.config.base`, `hds.config.labels`, `hds.pin_words`, `hds.signal_names`, `hds.vocabulary` | R-PLAN-53, R-CHG-02, R-DOCF-02, R-REC-07 |
| `hds.connection_list` | 33 | The connection list of a folder of harnesses (`harness-design-studio wires --project DIR`). | A folder of `.yml` files and their sidecars (`HarnessView`) | The box pins that the harnesses reach and the pins two of them claim; TSV, CSV, `.ods` | `hds.adapter`, `hds.config`, `hds.files`, `hds.give_way`, `hds.harness_sides`, `hds.inline`, `hds.meta`, `hds.ods`, `hds.pin_rows`, `hds.verify_icd` | R-PRJ-01, R-PRJ-02, R-PRJ-03, R-PRJ-04, R-PRJ-07, R-PRJ-32, R-TPLFIX-82, R-MATE-07, R-PERF-05, R-PERF-08, R-HF-82, R-CHKF-16, R-PERF-34, R-PERF-35, R-PERF-70, R-PERF-101, R-PERF-172, R-PERF-174 |
| `hds.count_cache` | 4 | The counts of the values to fill in kept between sessions in the user's cache folder (LAG3-05: the count of a 400-harness project ran 17-28 s on Windows after each open, though nothing had changed since the last session). | A harness view with its config; the cache file of the counts in the user's cache folder | The count of the values to fill in kept for that view, or none; the cache file | `hds` | R-PERF-100 |
| `hds.device_pins` | 39 | Every pin of a device and where it goes through the harnesses of a folder (roadmap R155). | The connection list of a folder, its free pins and the pin lists of the library | Every pin of a device: harness, wire, far end, or free (the window Pins of OBC…) | `hds.adapter`, `hds.connection_list`, `hds.files`, `hds.free_pins`, `hds.library`, `hds.mate_sheet`, `hds.ods`, `hds.part_uses`, `hds.pin_rows`, `hds.signal_rows` | R-NET-01, R-NET-02, R-NET-03, R-NET-04, R-GAPF-02, R-GAPF-03, R-SIG-11, R-NET-09, R-NET-10, R-CHKF-10, R-CHKF-14, R-PARTUSE-06, R-PERF-23, R-CHKI-05, R-PERF-151, R-PERF-174 |
| `hds.diff` | 21 | The difference of two harnesses (`harness-design-studio diff OLD NEW`). | Two harnesses (files, or a file of a Git revision) with their sidecars | The added, removed and changed objects, as text or JSON | `hds.adapter`, `hds.blocks`, `hds.git_show`, `hds.meta`, `hds.pin_rows` | R-CLI-09, R-META-01, R-CORE-40, R-REL-03, R-CHG-07, R-PRJDIFF-01, R-PERF-28, R-REC-19, R-V645R-04, R-V645R-05 |
| `hds.dot_limit` | 10 | A time limit on each Graphviz `dot` call that WireViz makes (roadmap R200). | A Graphviz `dot` call of WireViz (through the `graphviz` package) | Its result within the time limit; else the `dot` process ended and `DotStopped` | `hds.dot_names`, `hds.dot_output` | R-DOT-01, R-DOT-02, R-DOT-03, R-DOT-04, R-DOT-09, R-DOT-11, R-DOT-15, R-CHKH-13, R-PATH-01, R-PATH-03, R-PATH-07 |
| `hds.dot_names` | 4 | Names that Graphviz `dot` can read on Windows (roadmap R217, findings of R216). | A `dot` command and its folder; the path of the `dot` program | ASCII names for the files whose names Windows would change for `dot`, the outputs under their real names; the short name of a Graphviz folder; why such a folder cannot draw | — | R-PATH-01, R-PATH-02, R-PATH-03, R-PATH-07 |
| `hds.dot_output` | 4 | Whether a Graphviz `dot` that has not ended has finished its drawing (DOTSTOP-01). | A running `dot` call: its command, what it wrote so far, its CPU time | Whether its drawing is whole and settled, so that `dot` may be ended and the drawing used | — | R-DOT-15, R-CHKK-06 |
| `hds.drawn_texts` | 6 | The texts of a WireViz harness that Graphviz cannot draw (E2E-H-04). | The connectors and cables of a WireViz dict; the dict before and after an edit | The texts with an `&`, `<` or `>` that Graphviz cannot draw, with the field and what to type instead | — | R-E2EC-02, R-E2EC-03, R-E2EC-04, R-VAL1-02, R-V645F4-03, R-V645F4-04 |
| `hds.drc` | 21 | Design rule check (DRC) of one harness: `run_drc(view)` runs every rule on the `HarnessView` (the WireViz harness, its sidecar and the config folder) and applies the waivers of the sidecar. | `HarnessView` | `DrcReport` | `hds.adapter`, `hds.config`, `hds.drc.build_rules`, `hds.drc.context`, `hds.drc.diagram_rules`, `hds.drc.electrical`, `hds.drc.library_rules`, `hds.drc.print_rules`, `hds.drc.release`, `hds.drc.report`, `hds.drc.req_rules`, `hds.drc.review_rules`, `hds.drc.rules`, `hds.drc.standard_rules`, `hds.drc.workmanship_rules`, `hds.print_sheet`, `hds.provenance` | R-CLI-02, R-DRC-11, R-TPLFIX-22, R-DRC-28, R-REL-02, R-BLK-21, R-REQ-03, R-BOXC-04, R-HF-96, R-DOCF-02, R-CHKH-03, R-CHKH-05, R-REV-01, R-REV-02, R-PERF-134, R-VAL3-14, R-VAL1-07, R-VAL1-14 |
| `hds.drc.build_rules` | 21 | The rules on the build data of the sidecar: where lengths are measured to, where each shield end lands, and the record of a person's check of a connector against its ICD. | The rule context | Findings and not-checked items; the check hash | `hds.adapter`, `hds.drc.context`, `hds.drc.rules`, `hds.pin_rows` | R-DRC-02, R-DRC-05, R-DRC-08, R-DRC-09, R-PRJ-30, R-TYP-08 |
| `hds.drc.context` | 21 | What the rules share: the rule record, the collector of one rule's results, and a read-only context over the `HarnessView` (config values with their checks, parts, nets, mates, levels and directions). | `HarnessView` | The rule record and the context the rules share | `hds.adapter`, `hds.config`, `hds.drc.report`, `hds.meta`, `hds.pin_rows`, `hds.signal_names` | R-CORE-21, R-DRC-01, R-DRC-02, R-DRC-03, R-TPLFIX-20, R-TPLFIX-74, R-DRC-22, R-SIG-01, R-HF-18, R-HF-64, R-SJ-02, R-HF-96, R-BLD-50, R-CHKH-03, R-PERF-131, R-VAL1-04 |
| `hds.drc.diagram_rules` | 21 | The rules on a harness and the project around it: its block diagram (roadmap R26) and the other harnesses of its folder (roadmap R85). | The sidecar harness.implements, the mates, the block diagram of the folder | The findings of interface-tie; the tie problems that blocks verify shares | `hds.adapter`, `hds.blocks`, `hds.config`, `hds.drc.context`, `hds.inline`, `hds.meta`, `hds.vocabulary` | R-DRC-28, R-DRC-29, R-DRC-30, R-DRC-31, R-BLK-21, R-BLK-22, R-PRJ-33, R-PERF-08, R-HF-80, R-HF-33, R-BOXC-01, R-BOXC-02, R-BOXC-03, R-BOXC-04, R-BOXC-05, R-BOXC-06, R-BOXC-07, R-BOXC-12, R-HFF-70, R-PROP-15, R-PERF-132, R-PERF-133, R-V645B-05 |
| `hds.drc.electrical` | 21 | The electrical rules of the archive (`drc/electrical.py`) and its link rules, on a WireViz harness and its sidecar. | The rule context | Findings and not-checked items of the rules | `hds.adapter`, `hds.drc.context`, `hds.drc.diagram_rules`, `hds.pin_rows`, `hds.signal_names` | R-ARCH-03, R-RULE-01, R-DRC-02, R-DRC-03, R-TPLFIX-71, R-DRC-20, R-TPLFIX-20, R-TPLFIX-21, R-TPLFIX-76, R-DRC-22, R-DRC-23, R-SIG-01, R-SIG-04, R-HF-19, R-HF-33, R-HF-93, R-HF-94, R-PERF-130, R-PERF-131, R-V645B-05 |
| `hds.drc.library_rules` | 21 | The rule on a connector that came from the connector library (roadmap R4). | The rule context; the connector library folder of `config/library.json` | Findings and not-checked items; what differs from a library entry | `hds.adapter`, `hds.config`, `hds.drc.context`, `hds.meta`, `hds.pin_rows` | R-PLAN-44, R-DOC-08, R-LIB-31, R-LIB-34, R-LIB-37, R-LIB-38, R-HF-26, R-LIB-78, R-LIB-80, R-E2ED-03 |
| `hds.drc.numbers` | 21 | Exact arithmetic for the rules that add and multiply values: the net current balance and the voltage drop. | Values written in files | Exact decimal numbers, lengths, AWG sizes | — | R-DRC-06, R-V645F4-01 |
| `hds.drc.parts` | 21 | Import a parts list into `config/parts.json`, offline: CSV, TSV, JSON (a list of flat records, or one list inside an object such as a paged export), XLSX and ODS (the first visible sheet, ODS through `hds.odf_read`), and an InvenTree part export in CSV or JSON. | A CSV, TSV, JSON or XLSX parts list | `config/parts.json` | `hds.config`, `hds.odf_read` | R-CLI-06, R-PLAN-03, R-DRC-06, R-CFG-04, R-BUD-06, R-EXC-07, R-MAT-01, R-MAT-02, R-MAT-03, R-MAT-05, R-BOMR-03, R-TPLFIX-46, R-TPLFIX-37, R-HFF-06, R-REC-06, R-VAL2-09 |
| `hds.drc.print_rules` | 21 | The rules on the drawing of a harness: its texts (E2E-H-04) and its print (R104 TPL-17). | The rule context, `plan.json` `pdf_min_text_mm` | Findings and not-checked items of pdf-text-size | `hds.adapter`, `hds.drawn_texts`, `hds.drc.context`, `hds.print_sheet` | R-TPLFIX-86, R-HF-96, R-CHKH-02, R-CHKH-03, R-VAL1-02, R-V645F4-04 |
| `hds.drc.release` | 21 | The release readiness check: what still blocks handing a harness over, read from the rule report (`run_drc`) and the config folder. | `HarnessView`, `DrcReport` | `ReleaseCheck`: the release blockers, as text and JSON (nothing stored) | `hds.adapter`, `hds.config`, `hds.drc.report`, `hds.meta` | R-DOC-07, R-REL-01, R-REL-02, R-BLK-22, R-BOMR-12, R-WKM-02, R-REV-01 |
| `hds.drc.report` | 21 | What a design rule check returns: findings, waived findings, waivers that did not apply, and the rules (or parts of rules) that were not checked, with the reason. | Findings, the waivers of the sidecar | `DrcReport` as text and JSON | `hds.config`, `hds.meta`, `hds.pin_rows`, `hds.provenance` | R-CORE-05, R-OUT-01, R-RULE-02, R-DRC-01, R-CFG-05, R-TPLFIX-22, R-TPLFIX-23, R-DRC-24, R-CORE-40, R-VAL3-14, R-VAL1-04, R-VAL1-12 |
| `hds.drc.req_rules` | 21 | The rule on the requirement IDs of the sidecar (roadmap R20). | The rule context; the known requirement IDs of `config/requirements.csv` | Findings and not-checked items; the items of a sidecar that name requirement IDs | `hds.drc.context`, `hds.meta`, `hds.pin_rows`, `hds.reqs` | R-REQ-03 |
| `hds.drc.review_rules` | 21 | The rules of a review of a harness plan: data that the build and the other rules need and that the harness does not give, and the colour code of the project. | The rule context | Findings and not-checked items of the rules | `hds.config`, `hds.drc.context`, `hds.drc.parts`, `hds.harness_sides`, `hds.pigtail`, `hds.pin_rows` | R-TPLFIX-03, R-DRC-11, R-CFG-06, R-TPLFIX-22, R-DRC-21, R-DRC-23, R-CORE-41, R-BOMR-12, R-PIG-05, R-PIG-06, R-TPLFIX-61, R-BLD-50, R-DOCF-05, R-YAML-03, R-E2EC-02 |
| `hds.drc.rules` | 21 | The rules of the archive's `drc/rules.py`: several wires on one pin, mating halves, look-alike connectors, approved parts, contact and wire current, shield grounding, category and EMC class separation. | The rule context | Findings and not-checked items of the rules | `hds.adapter`, `hds.drc.context`, `hds.drc.electrical`, `hds.drc.numbers`, `hds.pin_rows` | R-RULE-01, R-DRC-04, R-DRC-06, R-DRC-07, R-DRC-10, R-DRC-23, R-DRC-25, R-RATE-03, R-RATE-04, R-RATE-05, R-RATE-06, R-BLD-50, R-HFF-28, R-HFF-71, R-GAPF-18, R-REV-02, R-VAL1-04, R-VAL1-14 |
| `hds.drc.standard_rules` | 21 | The rules of the archive's `drc/standard_rules.py`: requirements of ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C and ESCC 3901. | The rule context | Findings and not-checked items of the rules | `hds.adapter`, `hds.drc.context`, `hds.drc.rules`, `hds.pin_rows` | R-RULE-01, R-ROWS-02, R-DRC-25, R-VAL1-04, R-VAL1-14 |
| `hds.drc.workmanship_rules` | 21 | The rules on splices and joints that a workmanship standard asks for (roadmap R97). | The rule context and the limits of `config/workmanship.json` | Findings and not-checked items of the splice and joint rules | `hds.drc.context`, `hds.workmanship` | R-SJ-10, R-WKM-06, R-WKM-07, R-WKM-08, R-VAL1-07 |
| `hds.example_copy` | 24 | The examples that ship with the program (package data `hds/examples`), and a copy of one of them into a folder that a person chooses (File > Open example… of the Workbench). | The examples (package data), a folder | The list of the examples; a copy of one with its sidecar and config folder | `hds.blocks`, `hds.meta` | R-GUI-04, R-EX-06, R-EX-13, R-BLK-85, R-MAT-08, R-HF-17 |
| `hds.export` | 59 | The export: every output of one harness into one folder. | A WireViz `.yml` file with its sidecar and config folder, an output folder | The WireViz outputs, the harness plan, the rule report and the provenance file; `ExportResult` | `hds`, `hds.adapter`, `hds.config`, `hds.dot_limit`, `hds.dot_names`, `hds.drawn_texts`, `hds.drc`, `hds.files`, `hds.harness_pdf`, `hds.meta`, `hds.odf_read`, `hds.ods`, `hds.overview_pdf`, `hds.print_sheet`, `hds.provenance`, `hds.thread_output`, `wireviz`, `wireviz.wireviz`, `wireviz.wv_bom`, `wireviz.wv_helper` | R-OVW-07, R-BLD-25, R-CORE-43, R-CORE-45, R-OUT-04, R-OUT-05, R-OUT-07, R-OUT-08, R-OUT-09, R-OUT-11, R-OUT-12, R-REL-01, R-OUT-13, R-AIT-01, R-AIT-04, R-TPLFIX-85, R-HF-21, R-PEXP-04, R-PDF-10, R-PDF-11, R-PDF-16, R-CLBL-10, R-CLBL-12, R-CLBL-13, R-CLBL-14, R-CLBL-20, R-CLBL-23, R-VISF-07, R-VISG-41, R-VISG-45, R-VISF-01, R-HF-91, R-HF-95, R-HF-96, R-HFF-23, R-HFF-24, R-HFF-25, R-HFF-53, R-HFF-54, R-HFF-63, R-GAPF-15, R-GAPF-23, R-DOT-01, R-DOT-04, R-DOT-05, R-CHKH-02, R-CHKH-04, R-CHKH-12, R-PATH-02, R-PATH-03, R-PERF-69, R-E2EC-04, R-PERF-134, R-PERF-162, R-VAL2-02, R-VAL2-05, R-V645S-04, R-V645S-05, R-V645U-01, R-DP47-03 |
| `hds.family_gaps` | 15 | The connectors that look like a member of a contact rating family and that no family matches (R104 TPL-28). | The connectors of a harness or a project folder, the `families` of `parts.json` | The connectors that no family rates, with the MPN to add; the edit of `parts.families` that adds it | `hds.adapter`, `hds.config`, `hds.meta` | R-TPLFIX-53, R-TPLFIX-55 |
| `hds.field_numbers` | 17 | The number of an own field as a person writes it, in one place for the field editor of the System tab (`hds.gui.block_fields.parse_value`) and Import list (`hds.block_import`) (HF5-07). | The text of a number field as a person types it or a cell of a list holds it | The number, or why it is refused (a thousands-grouped text with its two readings) | `hds.blocks` | R-HF-83 |
| `hds.file_names` | 0 | Names that Windows keeps for a device: CON, PRN, AUX, NUL, COM1 to COM9 and LPT1 to LPT9, in any case, also with an extension (`con.csv`). | A name that becomes a file or folder name (a harness, a library device, a kind) | The Windows device name it stands for (CON, AUX, NUL...), and a message that says why it is refused, with another name | — | R-BLD-43, R-E2EA-11 |
| `hds.files` | 3 | Safe file handling for the `.yml` and the `.meta.yaml` of a harness. | A file to write or watch; its lock file and autosave copies | Atomic writes with one `.bak`, lock files, content hashes, disk errors in words | `hds.file_names` | R-GUI-03, R-FILE-02, R-FILE-03, R-FILE-05, R-CORE-42, R-CORE-43, R-FILE-07, R-BLK-17, R-BLD-43, R-DOCF-27, R-GAPF-11, R-GAPF-12, R-GAPF-15, R-PATH-09, R-PATH-10, R-E2EA-02, R-E2EA-10, R-V645F4-09 |
| `hds.free_pins` | 35 | The free pins of each box connector of a folder of harnesses (roadmap R154). | The connection list of a folder, the pin lists of the library devices, the blocks | The free pins of each box connector (spare, not connected, not known): `.ods`, JSON | `hds.adapter`, `hds.blocks`, `hds.config`, `hds.connection_list`, `hds.give_way`, `hds.library`, `hds.mate_sheet`, `hds.ods`, `hds.pin_rows` | R-FREE-01, R-FREE-02, R-FREE-03, R-FREE-04, R-FREE-05, R-FREE-06, R-FREE-07, R-GAPF-02, R-GAPF-03, R-PERF-70, R-CHKI-05, R-PERF-88, R-PERF-172 |
| `hds.git_author` | 4 | The author of the last Git commit of the folder of a file, read from the files of `.git`. | The `.git` files of a folder | The author name of the last commit | — | R-GUI-10 |
| `hds.git_show` | 4 | Read one file of a Git revision with the local `git show` (for `harness-design-studio diff`), read the files of one folder of a revision at once (`git_folder`, the project diff: one `git ls-tree` and one `git cat-file --batch` for any number of harnesses, PERF-02), name the revision a file is at (`git_revision`, the title line of a block diagram PDF), list the tags of the repository (`git_tags`, the revisions offered by Highlight > Changed since…), and tell whether a folder is in a Git work tree at all (`git_work_tree`, Design > Change register… > Suggest from Git…). | A Git revision and a path; a file | The file of that revision (local `git show`); the commit the file is at | — | R-CLI-09, R-PRJ-18, R-BLK-30, R-PDF-03, R-PDF-04, R-VISG-02, R-VIEW-10, R-HFF-76, R-PRJDIFF-01, R-PERF-28, R-DP47-05 |
| `hds.give_way` | 8 | Points in the long loops over the harnesses of a project where a worker of the Workbench can give way to work that the person waits for (V645-S-01). | A call that a worker gives for the long loops over the harnesses of a project | Its call at the start of each harness, device or row of those loops (nothing without one) | — | R-PERF-172 |
| `hds.gui` | 62 | The hds desktop editor (PySide6). | — | The text shown when Qt is missing | — | R-BLD-24 |
| `hds.gui.a11y` | 62 | Accessible names: each control of the Workbench has one, for screen readers. | The widgets of a window | The accessible names of its controls | `hds.gui.strings` | R-GUI-15, R-A11Y-01, R-A11Y-03, R-A11Y-10, R-A11Y-12, R-A11Y-14, R-A11Y-32, R-A11Y-33, R-A11Y-37, R-HFF-38, R-HFF-84, R-HFF-95, R-A11Y-51, R-A11Y-52, R-A11Y-53, R-A11Y-64, R-A11Y-70, R-A11Y-72, R-A11Y-80, R-VISF-48, R-A11Y-96, R-A11Y-110, R-A11Y-111, R-A11Y-112, R-W422-01, R-VIS10-06 |
| `hds.gui.add_connector_dialog` | 62 | The window Add connector: a connector from the parts list or the library, or a new one. | The document, the parts list, the library | A new connector in the document | `hds.drc.parts`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme`, `hds.library`, `hds.yaml_writer` | R-ARCH-16, R-MAT-06, R-A11Y-33, R-HFF-62, R-HFF-87, R-A11Y-53 |
| `hds.gui.app` | 62 | Start the Workbench: `harness-design-studio-gui [file.yml]` or `harness-design-studio gui [file.yml]` (short aliases: `hds-gui`, `hds gui`). | Command line arguments | The running Workbench | `hds.export`, `hds.gui`, `hds.gui.a11y`, `hds.gui.appicon`, `hds.gui.main_window`, `hds.gui.preferences`, `hds.gui.recent`, `hds.gui.strings`, `hds.gui.untitled` | R-CLI-08, R-OUT-09, R-GUI-88, R-BLK-62, R-VIS-08, R-WALK-19, R-PERF-67, R-VIS10-08, R-PERF-156, R-VAL3-15, R-PREF-02 |
| `hds.gui.appicon` | 62 | The application icon and logo (the logo of HDS 5.3). | The logo (package data) | The window icon and the logo | `hds.gui` | — |
| `hds.gui.block_canvas` | 62 | The canvas of the block diagram editor on the System tab (`hds.gui.block_editor`), draw.io-like. | The block diagram (`Diagram`), the mouse and the keys | The canvas of the block diagram (the drawing of `blocks export`); the edits it asks for | `hds.block_edit`, `hds.block_outputs`, `hds.gui.block_canvas_items`, `hds.gui.block_canvas_view`, `hds.gui.fill_count`, `hds.gui.strings` | R-ARCH-59, R-ARCH-60, R-BLK-11, R-BLK-13, R-BLK-14, R-BLK-25, R-BLK-44, R-BLK-66, R-BLK-69, R-BLK-70, R-VIS-09, R-VIS-12, R-VIS-15, R-UX-46, R-BLK-77, R-BLK-84, R-BLK-87, R-BLK-88, R-BLK-89, R-PORT-03, R-PORT-05, R-VIEW-01, R-VIEW-06, R-VIEW-08, R-FOLD-07, R-VISC-15, R-HF-61, R-KEY-01, R-KEY-04, R-KEY-05, R-KEY-06, R-KEY-07, R-A11Y-03, R-A11Y-05, R-A11Y-15, R-VISD-07, R-VISD-10, R-A11Y-30, R-A11Y-37, R-HFF-32, R-VISG-66, R-VISG-67, R-HFF-56, R-WALK-03, R-PERF-59 |
| `hds.gui.block_canvas_base` | 62 | The lowest layer of the canvas of the block diagram (`hds.gui.block_canvas`, roadmap R137): its state and signals, the diagram drawn (faint parts, ports, change marks), the selection and its marks, the words a screen reader hears, and the bend points of the selected link. | The block diagram (`Diagram`), its ports, the highlight, the change marks | The state of the canvas; the diagram drawn, the selection and what it says | `hds.block_outputs`, `hds.block_ports`, `hds.blocks`, `hds.gui.a11y`, `hds.gui.block_canvas_items`, `hds.gui.block_canvas_words`, `hds.gui.block_drawing_job`, `hds.gui.strings`, `hds.gui.theme` | R-ARCH-59, R-ARCH-60, R-A11Y-56, R-A11Y-70, R-CHKF-18, R-PERF-45, R-PERF-48, R-PERF-55, R-PERF-56, R-PERF-58, R-PERF-61, R-A11Y-121 |
| `hds.gui.block_canvas_commands` | 62 | The edits of the block diagram on the System tab: a change of the Properties, a new block, frame or link (also one dropped on empty ground), delete (asking first for a link that a harness builds), Select all, Align, one change on several selected items (R69), Copy, Cut, Paste, the lines and their bend points, the arrow keys and Link selected blocks (R86). | The block diagram, the selection, the clipboard, a block diagram file to insert | Diagram edits: add, link, delete, align, copy, cut, paste, lines, bend points | `hds.block_edit`, `hds.block_harness`, `hds.block_outputs`, `hds.block_ports`, `hds.block_verify`, `hds.blocks`, `hds.gui.a11y`, `hds.gui.block_canvas_items`, `hds.gui.block_editor_base`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.project_rename` | R-ARCH-09, R-ARCH-80, R-BLK-90, R-BLK-93, R-BLK-95, R-RED-16, R-HF-76, R-HF-78, R-HF-79, R-FOLD-06, R-MULTI-03, R-MULTI-04, R-HF-68, R-HF-56, R-HF-57, R-PASTE-01, R-PASTE-02, R-PASTE-03, R-PASTE-04, R-KEY-01, R-KEY-02, R-KEY-04, R-KEY-07, R-VISD-01, R-VISD-22, R-VISD-16, R-HFF-31, R-WALK-02, R-WALK-03, R-PROP-34, R-RECD-02 |
| `hds.gui.block_canvas_items` | 62 | The items of the canvas of the block diagram (`hds.gui.block_canvas`), no layer of it: the sizes and keys of the canvas, the colours of the drawing on the screen (`screen`, `line_colour`, light and dark), the key of an item (`kind_of`, `name_of`), the text item (`TextItem`) and the picture of a block type. | A key of the block diagram, the theme | The sizes and keys of the canvas, the screen colours, the text item, a type picture | `hds.block_outputs`, `hds.blocks`, `hds.gui.theme` | R-ARCH-59, R-ARCH-63, R-VISF-43, R-PERF-55, R-PERF-61, R-VIS10-19 |
| `hds.gui.block_canvas_view` | 62 | The middle layer of the canvas of the block diagram (`hds.gui.block_canvas`, roadmap R137), on `BlockCanvasBase`: what lies under a point, zoom and fit, the edits that a drag asks for (move, resize, bend points), the walk by keyboard and the menu of the selection; and a change that draws nothing new (the notes of a block) keeps the drawing (LAG3-04). | The canvas, a point of it, the keys | What lies under a point, zoom and fit, the edits a drag asks for, the walk, the menus | `hds.block_edit`, `hds.block_outputs`, `hds.block_ports`, `hds.blocks`, `hds.gui.a11y`, `hds.gui.block_canvas_base`, `hds.gui.block_canvas_items`, `hds.gui.block_drawing_job`, `hds.gui.strings`, `hds.gui.theme` | R-ARCH-59, R-ARCH-60, R-A11Y-56, R-WALK-03, R-PERF-89, R-PERF-122, R-PERF-125, R-PERF-126, R-PERF-155, R-VIS10-17 |
| `hds.gui.block_canvas_words` | 62 | The accessible description of the canvas of the block diagram and when a screen reader says it (`hds.gui.block_canvas_base`): what the canvas shows (`describe`) is said when it changes (on Windows also while the canvas has the focus, A11YWIN-01). | What the canvas of the block diagram shows in words; whether a drawing follows | The accessible description of the canvas, and when a screen reader says it | `hds.gui.a11y`, `hds.gui.strings` | — |
| `hds.gui.block_dialogs` | 62 | The small windows of the block diagram editor (`hds.gui.block_editor`) that ask before a larger change: *Add copies…* (redundant copies of a block, roadmap R38) and *Insert subsystem…* (a subsystem of another `system.blocks.yaml`, roadmap R39). | The block diagram, the selected block; a block diagram file to insert a subsystem of | Add copies… and Insert subsystem…: what will be added and the names, before any change | `hds.block_edit`, `hds.blocks`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme` | R-RED-01, R-RED-02, R-RED-04, R-RED-17, R-SUB-03, R-SUB-04, R-SUB-05, R-SUB-06, R-PORT-01, R-VISC-20, R-HF-86, R-VIS10-10 |
| `hds.gui.block_drawing_job` | 62 | The drawing of a big block diagram in a worker thread (speed audit R220, LAG-01 and LAG-10). | The block diagram, the status of its links, the change marks and the boundary shown | The drawing of a slow block diagram, made in a worker thread while the window answers (LAG-01, LAG-10) | `hds.block_outputs`, `hds.blocks`, `hds.gui.fill_count` | R-PERF-48, R-PERF-58, R-PERF-61, R-PERF-89, R-PERF-90, R-PERF-123 |
| `hds.gui.block_editor` | 62 | The block diagram of a project, edited in place on the System tab of the Workbench (R25, R26; since 6.21 no window of its own). | `system.blocks.yaml` of a project folder, the layers of the editor | The block diagram editor on the System tab: its widgets, signals and head | `hds.block_outputs`, `hds.block_verify`, `hds.blocks`, `hds.connection_list`, `hds.device_pins`, `hds.free_pins`, `hds.gui.a11y`, `hds.gui.block_canvas`, `hds.gui.block_editor_actions`, `hds.gui.block_editor_base`, `hds.gui.block_fields`, `hds.gui.block_harness_commands`, `hds.gui.block_properties`, `hds.gui.link_check_job`, `hds.gui.lookup`, `hds.gui.strings`, `hds.gui.theme`, `hds.vocabulary` | R-ARCH-09, R-ARCH-11, R-ARCH-73, R-DOC-06, R-BLK-10, R-BLK-12, R-BLK-14, R-BLK-15, R-BLK-16, R-BLK-17, R-BLK-18, R-BLK-19, R-BLK-25, R-BLK-27, R-BLK-28, R-BLK-44, R-REQ-18, R-REQ-19, R-BLK-53, R-TYP-06, R-BLK-66, R-BLK-69, R-BLK-71, R-BLK-72, R-VIS-13, R-VIS-14, R-VIS-16, R-VIS-17, R-UX-46, R-BLK-75, R-POL-03, R-POL-06, R-BLK-84, R-BLK-87, R-BLK-88, R-RED-01, R-RED-05, R-RED-06, R-SUB-01, R-SUB-06, R-SUB-07, R-SUB-08, R-REN-07, R-PORT-01, R-PORT-03, R-PORT-04, R-PORT-05, R-UX-54, R-UX-55, R-HF-19, R-HF-01, R-HF-03, R-HF-04, R-HF-05, R-HF-06, R-HF-07, R-FLD-10, R-TST-06, R-PERF-07, R-PERF-08, R-HF-43, R-VIEW-06, R-VISB-04, R-KEY-02, R-KEY-06, R-BLK-96, R-HFF-33, R-VISH-13, R-GAPF-29, R-VISF-48, R-PERF-46, R-PROP-27, R-CHKI-01, R-CHKI-06 |
| `hds.gui.block_editor_actions` | 62 | The actions of the block diagram editor and where they show: the action table (text, key, icon), the Diagram menu of the Workbench, the toolbar and how it fits its width; the Highlight menu (roadmap R57); Export list, Import list, Check, Tie by id and a new id of a link with the sidecars that name it (REC-09) (a layer of `hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`). | The block diagram | The actions, the Diagram menu and the toolbar of the editor; the list, Check | `hds.block_boundary`, `hds.block_edit`, `hds.block_import`, `hds.block_outputs`, `hds.block_ports`, `hds.block_tie`, `hds.block_verify`, `hds.blocks`, `hds.files`, `hds.gui.a11y`, `hds.gui.block_editor_base`, `hds.gui.block_file_commands`, `hds.gui.block_highlight`, `hds.gui.block_properties`, `hds.gui.carry_dialog`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.import_list_dialog`, `hds.gui.strings`, `hds.gui.theme`, `hds.project_rename` | R-ARCH-09, R-ARCH-80, R-BLK-90, R-RED-16, R-VIEW-01, R-VIEW-02, R-VIEW-07, R-HF-39, R-HF-77, R-FOLD-06, R-PDF-05, R-PDF-06, R-BLIST-01, R-BLIST-08, R-NEWH-05, R-VIEW-10, R-VIEW-15, R-VIEW-22, R-VIEW-23, R-HF-54, R-VISB-05, R-VISB-11, R-KEY-05, R-KEY-07, R-KEY-08, R-A11Y-05, R-VISD-06, R-VISD-08, R-HFF-04, R-HFF-32, R-HFF-33, R-VISH-11, R-VISH-12, R-HFF-56, R-HFF-76, R-HFF-82, R-DOCF-03, R-DOCF-20, R-A11Y-65, R-NET-05, R-VIEW-29, R-BOUND-08, R-CHKF-15, R-A11Y-100, R-PROP-06, R-VIS10-03, R-VIS10-04, R-PERF-153, R-RECD-01, R-VAL3-01 |
| `hds.gui.block_editor_base` | 62 | The state of the block diagram editor on the System tab and what every part of it needs. | The block diagram, the harnesses of its folder | The state of the editor; the head, the selection, the status of the planned links, the undo steps | `hds.adapter`, `hds.block_changes`, `hds.block_edit`, `hds.block_highlight`, `hds.block_outputs`, `hds.block_ports`, `hds.block_tie`, `hds.block_verify`, `hds.blocks`, `hds.config`, `hds.connection_list`, `hds.files`, `hds.gui.a11y`, `hds.gui.block_canvas`, `hds.gui.block_canvas_items`, `hds.gui.block_editor_head`, `hds.gui.block_highlight`, `hds.gui.block_properties`, `hds.gui.carry_dialog`, `hds.gui.dialogs`, `hds.gui.harness_reading`, `hds.gui.plan_reading`, `hds.gui.strings`, `hds.library`, `hds.ods`, `hds.project_rename`, `hds.project_status`, `hds.reqs`, `hds.vocabulary` | R-ARCH-09, R-ARCH-10, R-ARCH-72, R-ARCH-74, R-ARCH-76, R-BLK-95, R-TST-12, R-VIEW-01, R-VIEW-02, R-VIEW-05, R-VIEW-07, R-HF-22, R-HF-25, R-HF-30, R-HF-76, R-HF-79, R-FOLD-07, R-VIEW-11, R-VIEW-13, R-VIEW-19, R-HF-69, R-HF-73, R-VISB-03, R-VISB-04, R-KEY-05, R-KEY-07, R-VISD-07, R-VISD-16, R-BLK-96, R-HF-97, R-HFF-32, R-VISH-13, R-HFF-56, R-HFF-57, R-HFF-77, R-HFF-78, R-HFF-79, R-HFF-81, R-HFF-83, R-DOCF-10, R-FREE-08, R-VIEW-29, R-GAPF-29, R-CHKF-18, R-VISF-40, R-VISF-41, R-PERF-43, R-PERF-47, R-PERF-51, R-PERF-57, R-PERF-67, R-PROP-27, R-CHKI-01, R-CHKI-04, R-A11Y-120, R-A11Y-121, R-UPG-15, R-PROP-34, R-PERF-120, R-PERF-156, R-V645E-01, R-V645E-03 |
| `hds.gui.block_editor_head` | 62 | The head of the System tab: what the highlight shows and its state line (roadmap R57, R73, R156), the line of a picture of the highlight (R140) and the state at the right of the head (saved, the problems, the status counts, the open harness). | The editor: its diagram, highlight, status and undo steps | What the highlight shows and its state line, the line of its picture, the head text | `hds.block_highlight`, `hds.block_outputs`, `hds.block_verify`, `hds.gui.a11y`, `hds.gui.block_editor_base`, `hds.gui.block_highlight`, `hds.gui.strings` | R-ARCH-72, R-ARCH-74, R-ARCH-75, R-ARCH-76, R-VISF-40, R-CHKI-06, R-A11Y-120, R-A11Y-121, R-HF-103, R-E2EB-02, R-VIS10-18 |
| `hds.gui.block_fields` | 62 | Your own fields of blocks and links in the Workbench (roadmap R48). | The own fields of a block or interface type (`config/types.json`), the selected item | The field rows of the System tab side panel; Fields… of the Types window (R48) | `hds.blocks`, `hds.field_numbers`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.strings`, `hds.gui.types_dialog`, `hds.types_edit`, `hds.vocabulary` | R-FLD-10, R-FLD-11, R-FLD-19, R-HF-37, R-HF-38, R-HF-79, R-MULTI-02, R-HF-67, R-A11Y-12, R-A11Y-14, R-HF-86, R-HF-83, R-HFF-03, R-A11Y-52, R-WHEEL-01 |
| `hds.gui.block_file_commands` | 62 | The file of the block diagram: the lock of another Workbench and Edit anyway, read, read again after a change on disk, every change written at once (the first write keeps the file as opened in `system.blocks.yaml.bak`), close; the types of the project (`config/types.json`) with Types…; and the count of the values still to fill in of the harnesses in the head (R157, `hds.gui.fill_count`); the pictures: Export picture…, Export subsystem picture…, Export picture with changes marked… and Copy as picture (moved from EditorActions by R183) (a layer of `hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`). | `system.blocks.yaml`, its lock file, `config/types.json` | The diagram read, read again and written at once, with the `.bak` of the file as opened; Types…; the pictures: SVG, PNG, PDF, the picture on the clipboard | `hds.block_edit`, `hds.block_highlight`, `hds.block_outputs`, `hds.blocks`, `hds.files`, `hds.gui.a11y`, `hds.gui.block_editor_base`, `hds.gui.block_editor_head`, `hds.gui.block_highlight`, `hds.gui.block_port_commands`, `hds.gui.block_properties`, `hds.gui.carry_dialog`, `hds.gui.dialogs`, `hds.gui.fill_count`, `hds.gui.gc_quiet`, `hds.gui.strings`, `hds.gui.types_dialog` | R-ARCH-09, R-ARCH-73, R-ARCH-81, R-ARCH-82, R-ARCH-83, R-ARCH-84, R-HF-39, R-KEY-02, R-BLK-96, R-DOCF-27, R-FILL-08, R-GAPF-07, R-GAPF-10, R-GAPF-13, R-CHKF-11, R-PERF-30, R-VISF-41, R-VISF-48, R-PERF-42, R-PERF-49, R-PERF-67, R-PERF-68, R-PERF-71, R-CHKI-01, R-HF-102, R-E2EB-01, R-E2EB-02, R-E2EB-03, R-VIS10-04, R-E2ED-06, R-PERF-156, R-VAL3-11, R-V645E-01, R-V645E-02 |
| `hds.gui.block_harness_commands` | 62 | The harnesses of the links of the block diagram: Show (the status per model), the harness open in the Workbench, Highlight (roadmap R57), a double-click on a link, Open harness, New harness…, Implement in open harness and a drag from a port that builds a planned link (a layer of `hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`). | The block diagram, the harnesses of its folder, the library of its config | Show, open a harness of a link, New harness…, Implement in open harness | `hds.block_changes`, `hds.block_edit`, `hds.block_harness`, `hds.block_outputs`, `hds.block_ports`, `hds.block_verify`, `hds.blocks`, `hds.git_show`, `hds.gui.a11y`, `hds.gui.block_canvas_commands`, `hds.gui.block_canvas_items`, `hds.gui.block_dialogs`, `hds.gui.block_highlight`, `hds.gui.dialogs`, `hds.gui.harness_reading`, `hds.gui.proposal_dialog`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.theme.tokens`, `hds.gui.window_header`, `hds.proposal`, `hds.vocabulary` | R-ARCH-09, R-ARCH-73, R-VIEW-04, R-HF-78, R-NEWH-05, R-NEWH-06, R-VIEW-10, R-VIEW-12, R-VIEW-15, R-HF-88, R-HF-89, R-VISB-02, R-VISB-06, R-VISB-16, R-HF-86, R-A11Y-52, R-GAPF-27, R-BOUND-08, R-WALK-14, R-PERF-43, R-PROP-06, R-PROP-27, R-PROP-28, R-CHKI-01, R-PROP-32, R-PROP-34, R-PROP-35, R-PROP-36, R-PERF-127, R-E2EB-07, R-E2EB-08, R-VIS10-07, R-VIS10-10, R-VIS10-24, R-V645V-02, R-V645B-01 |
| `hds.gui.block_highlight` | 62 | Highlight on the System tab (roadmap R57, R156, R170): the names of `hds.block_highlight`, where the highlight is worked out without Qt, so that `blocks export --highlight` (R140) draws the same items faint as the canvas. | The names of `hds.block_highlight` | The highlight of the System tab, worked out without Qt (R57) | `hds.block_highlight` | R-RED-16, R-VIEW-01, R-VIEW-02, R-VIEW-03, R-VIEW-04, R-VIEW-10, R-HF-61 |
| `hds.gui.block_multi` | 62 | The page of the Properties (`hds.gui.block_properties`) when several items of the block diagram are selected (roadmap R69): the values they share, and one change for all of them. | Several selected blocks, links or subsystems of the block diagram | The values they share in the Properties; one change on each of them, one undo step | `hds.block_edit`, `hds.block_outputs`, `hds.blocks`, `hds.gui.block_canvas_items`, `hds.gui.block_editor`, `hds.gui.block_fields`, `hds.gui.block_properties`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.vocabulary` | R-HF-79, R-MULTI-01, R-MULTI-02, R-MULTI-05, R-MULTI-06, R-MULTI-07, R-MULTI-08, R-VISC-13, R-HF-67, R-HF-68, R-HFF-03, R-VISH-10, R-WALK-04 |
| `hds.gui.block_port_commands` | 62 | The ports of a block on the System tab: the connectors of its library device, added, edited and removed (a new library and a new device when the block has none), each one undo step that writes the device files back, the free pins of each of them over the harnesses of the folder for the side panel (R154), the window Pins of OBC… with every pin of the device and where it goes (R155) and the window Pins of IF-5… with the pins of one link as its harnesses build it (R202); a rename of a block, a subsystem or a link and the sidecars that follow it, Add copies… (R38) and Insert subsystem… (R39), each one undo step (moved from CanvasCommands by R183) (a layer of `hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`). | The block diagram, the library of its config, the sidecars of its folder, a block diagram file to insert | The ports of a block: connectors of its library device added, edited, removed; a rename (and the sidecars that follow); Add copies…, Insert subsystem… | `hds.block_edit`, `hds.block_harness`, `hds.block_outputs`, `hds.block_ports`, `hds.block_verify`, `hds.blocks`, `hds.config`, `hds.connection_list`, `hds.device_pins`, `hds.free_pins`, `hds.gui.a11y`, `hds.gui.block_dialogs`, `hds.gui.block_editor_base`, `hds.gui.block_harness_commands`, `hds.gui.carry_dialog`, `hds.gui.device_pins_window`, `hds.gui.dialogs`, `hds.gui.fill_count`, `hds.gui.link_check_job`, `hds.gui.link_pins_window`, `hds.gui.strings`, `hds.library`, `hds.link_pins`, `hds.project_rename` | R-ARCH-09, R-ARCH-73, R-ARCH-81, R-ARCH-82, R-ARCH-83, R-ARCH-84, R-HFF-31, R-HFF-56, R-NET-05, R-GAPF-04, R-LINK-07, R-CHKH-10, R-CHKH-11, R-CHKI-05, R-E2EB-06, R-PERF-152, R-PERF-170 |
| `hds.gui.block_properties` | 62 | The Properties at the right of the block diagram editor on the System tab (`hds.gui.block_editor`): one page per kind of selected item (the diagram, a block, a frame, an interface, several items: `hds.gui.block_multi`), and the texts and icons of the block and interface types in its choice boxes. | The selected item of the block diagram, the types of the project | The Properties at the right of the System tab; each change one undo step | `hds.block_edit`, `hds.block_outputs`, `hds.block_verify`, `hds.blocks`, `hds.free_pins`, `hds.gui.a11y`, `hds.gui.block_canvas_items`, `hds.gui.block_editor`, `hds.gui.block_fields`, `hds.gui.block_multi`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.strings`, `hds.gui.theme`, `hds.vocabulary` | R-ARCH-10, R-DRC-34, R-RED-16, R-FLD-18, R-HF-37, R-HF-79, R-FOLD-06, R-LINE-09, R-MULTI-01, R-HF-68, R-HF-58, R-HF-63, R-A11Y-12, R-HFF-03, R-A11Y-40, R-HFF-84, R-DOCF-27, R-DOCF-28, R-A11Y-51, R-FREE-08, R-NET-05, R-GAPF-02, R-GAPF-03, R-GAPF-04, R-GAPF-05, R-GAPF-06, R-WALK-06, R-PERF-47, R-RECD-01 |
| `hds.gui.carry_dialog` | 62 | The question after a rename that other files of the project follow (roadmap R43): the list of the values that would change (`hds.project_rename.Plan.lines`), then **Change them too** (the default), **Only here** or **Cancel**. | The plan of a rename that other sidecars follow (`hds.project_rename`) | The question with the list: Change them too or Only here | `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.project_rename` | R-REN-07, R-HF-33, R-HFF-31 |
| `hds.gui.cell_table` | 62 | A small table of text cells: the authors and revisions of the Inspector and the pin table. | Rows of text cells, pasted cells | A table view; edits of cells | `hds.gui.strings`, `hds.gui.theme` | R-GUI-18, R-GUI-19, R-GUI-52, R-CFG-08, R-VISH-20, R-HFF-46, R-A11Y-49, R-A11Y-62, R-PERF-80, R-PERF-81, R-PERF-84 |
| `hds.gui.change_register_dialog` | 62 | Design > Change register…: the changes of the open harness for the cable maker (roadmap R110). | The open harness (its sidecar change register), the version pattern, a Git revision | Design > Change register…: rows added, edited and removed, one undo step each | `hds.adapter`, `hds.change_register`, `hds.config`, `hds.git_show`, `hds.gui.a11y`, `hds.gui.cell_table`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.preferences`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.yaml_writer` | R-CHG-08, R-CHG-09, R-VISG-01, R-VISG-02, R-VISG-03, R-VISG-04, R-VISG-43, R-HFF-20, R-HFF-21, R-HFF-22, R-VISH-34, R-VISG-94, R-VISG-95, R-HFF-51, R-VIS10-10, R-PREF-04 |
| `hds.gui.check_dialog` | 62 | The Check window (the design rules of the harness) and the window that waives a finding. | The document, the rule report | The Check window; waivers in the sidecar | `hds.adapter`, `hds.config`, `hds.drc`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.lookup`, `hds.gui.preferences`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.print_sheet`, `hds.yaml_writer` | R-ARCH-16, R-TPLFIX-24, R-A11Y-19, R-VISF-21, R-VISE-21, R-VISE-26, R-HF-87, R-DOCF-21, R-GAPF-17, R-WALK-08, R-DOT-13, R-CHKH-03, R-REV-01, R-VIS10-10, R-VAL1-04, R-PREF-04 |
| `hds.gui.command_search` | 62 | Help > Find command… (Ctrl+Shift+P): every command of the menus of a window, found by its name (POL-05). | The menus of the window | Help > Find command…: the commands found by name; the one chosen runs | `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings` | R-UX-51, R-POL-08, R-VISE-12, R-A11Y-35, R-A11Y-50, R-PERF-24, R-A11Y-96, R-VIS10-11 |
| `hds.gui.commands` | 62 | One undo stack for the whole editor. | Edits of the user | The document, its undo stack and signals | `hds.adapter`, `hds.drawn_texts`, `hds.files`, `hds.gui.strings`, `hds.meta`, `hds.pigtail`, `hds.project_rename`, `hds.vocabulary`, `hds.yaml_words`, `hds.yaml_writer` | R-GUI-01, R-GUI-03, R-FILE-05, R-PERF-02, R-GUI-23, R-GUI-54, R-GUI-72, R-GUI-73, R-GUI-74, R-UX-45, R-REN-08, R-HF-35, R-HF-33, R-SJ-09, R-PIG-09, R-TPLFIX-62, R-PERF-11, R-HKEY-02, R-HFF-40, R-HFF-41, R-GAPF-28, R-YAML-06, R-YAML-07, R-CHKF-02, R-CHKF-04, R-CHKF-05, R-UPG-05, R-UPG-12, R-E2EA-01, R-E2EA-02, R-E2EA-03, R-E2EA-04, R-E2EA-07, R-E2EA-08, R-E2EA-09, R-E2EC-03 |
| `hds.gui.compare_dialog` | 62 | The window File > Compare with file… (REC-19): the open harness against another file of the harness, such as a copy that a supplier or a colleague sent back, with the logic of `harness-design-studio diff OLD NEW` (`hds.diff`). | The document, another file of the harness and its sidecar | The differences in the window (File > Compare with file…) | `hds.diff`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.lookup`, `hds.gui.strings` | R-REC-19 |
| `hds.gui.config_dialog` | 62 | The Config window: the config folder of the harness, its files, parts list and library. | The config folder, a parts list | Config files, the merged parts list | `hds.config`, `hds.drc.parts`, `hds.family_gaps`, `hds.gui.a11y`, `hds.gui.config_parts_view`, `hds.gui.config_value_editor`, `hds.gui.dialogs`, `hds.gui.library_offer`, `hds.gui.part_list_dialog`, `hds.gui.strings`, `hds.gui.theme` | R-ARCH-16, R-GUI-80, R-MAT-02, R-TPLFIX-46, R-TPLFIX-58, R-TPLFIX-59, R-CLBL-08, R-RATE-07, R-RATE-08, R-WKM-05, R-VISF-14, R-VISF-20, R-VISF-29, R-VISE-24, R-HFF-10, R-HFF-07, R-HFF-45, R-A11Y-72, R-A11Y-82, R-WALK-07, R-WALK-08, R-REC-01, R-REC-02, R-REC-03, R-REC-06, R-REC-07, R-REC-08, R-V645R-01, R-V645R-02 |
| `hds.gui.config_parts_view` | 62 | The parts side of the Config window: the summary of a parts import, the parts library line and Add MPNs to families… (`FamilyPickDialog`). | The result of a parts import, parts.json, the connectors that no family matches | The import summary, the parts library line, the Add MPNs to families window | `hds.config`, `hds.drc.parts`, `hds.family_gaps`, `hds.gui.dialogs`, `hds.gui.strings` | R-V645R-01, R-V645R-06 |
| `hds.gui.config_value_editor` | 62 | Edit… of the Config window: a structured value in a small table, not one line of JSON. | The value of a key of the config files and its JSON Schema | The value as rows or as JSON, given back to the Config window to set | `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme` | R-REC-08, R-V645V-04 |
| `hds.gui.crash_copies` | 62 | The autosave copies of the open harness in the window (the crash copies): where the copy of unsaved work goes, the offer of a copy when its file opens, and the question about it. | The open harness, its autosave copy and the record of the file state it was made from | The copy of unsaved work (next to the file or in the settings folder); the offer of a copy at open, which says when the file is newer | `hds.files`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.file_commands`, `hds.gui.start_card`, `hds.gui.strings`, `hds.meta` | R-E2EA-01, R-E2EA-02, R-E2EA-06, R-V645F4-05 |
| `hds.gui.device_pins_window` | 62 | The window **Pins of OBC…** of the System tab (roadmap R155): every pin of each connector of the device of a block and where it goes through all harnesses of the folder (`hds.device_pins`). | The pins of a device (`hds.device_pins`), read again when it shows | Pins of OBC…: a filtered list; Enter opens the harness with the wire selected | `hds.device_pins`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings` | R-NET-05, R-NET-06, R-NET-07, R-GAPF-01, R-NET-13, R-NET-14, R-CHKF-10, R-CHKF-14, R-VISF-45, R-VISF-48, R-A11Y-96, R-A11Y-106 |
| `hds.gui.device_window` | 62 | The devices of the connector library in the Workbench (Insert > Devices…, `hds.library`). | A connector library folder, `config/library.json`, a device table (CSV, `.ods`), a KiCad netlist, the document | The devices window; added device connectors; library device files (imported, removed, saved from harness connectors) | `hds.config`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.device_window_base`, `hds.gui.dialogs`, `hds.gui.kicad_import_dialog`, `hds.gui.library_offer`, `hds.gui.new_device_dialog`, `hds.gui.strings`, `hds.gui.theme`, `hds.library`, `hds.meta`, `hds.yaml_writer` | R-ARCH-61, R-ARCH-62, R-TPLFIX-42, R-GUI-21, R-GUI-22, R-GUI-30, R-GUI-31, R-GUI-32, R-GUI-33, R-VIS-06, R-LIB-53, R-HF-11, R-HF-12, R-HF-45, R-HF-36, R-HF-59, R-BLD-44, R-VISH-22, R-A11Y-72, R-WALK-05, R-WALK-17 |
| `hds.gui.device_window_base` | 62 | What the device windows share (`hds.gui.device_window`): the columns of a connector and a pin (`CONNECTOR_KEYS`, `PIN_KEYS`), whether a device exists and the question before it is replaced (`ask_replace`), the check of a device name (`valid_name`), the tree of connectors with a tick box each and the text of a box connector (`box_text`). | A connector library folder, a device name | The columns of a connector and a pin, the replace question, the connector tree | `hds.file_names`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.library` | R-ARCH-61, R-ARCH-63, R-VISH-21, R-VISH-22, R-VIS10-07, R-REC-16 |
| `hds.gui.dialog_commands` | 62 | The windows that the menus of the main window open: Add connector, Check, Check against ICD, Find, Find command, Go to, Project report, Export, Config, Types, Standards, the library, the devices, the requirements, the user manual (F1) and About. | The document, the config folder | The windows of the menus: Check, Find, Export, Config, Types, Library, About | `hds.adapter`, `hds.block_outputs`, `hds.blocks`, `hds.change_register`, `hds.config`, `hds.device_pins`, `hds.free_pins`, `hds.give_way`, `hds.gui.a11y`, `hds.gui.add_connector_dialog`, `hds.gui.change_register_dialog`, `hds.gui.check_dialog`, `hds.gui.command_search`, `hds.gui.commands`, `hds.gui.compare_dialog`, `hds.gui.config_dialog`, `hds.gui.device_window`, `hds.gui.dialogs`, `hds.gui.edit_commands`, `hds.gui.edit_dialogs`, `hds.gui.export_dialog`, `hds.gui.go_to`, `hds.gui.graphviz_check`, `hds.gui.icd_dialog`, `hds.gui.library_window`, `hds.gui.lookup`, `hds.gui.manual_window`, `hds.gui.project_diff_dialog`, `hds.gui.project_export_dialog`, `hds.gui.project_parts_dialog`, `hds.gui.report_dialog`, `hds.gui.requirements_dialog`, `hds.gui.retest_dialog`, `hds.gui.signal_rename_dialog`, `hds.gui.standards_dialog`, `hds.gui.start_card`, `hds.gui.strings`, `hds.gui.types_dialog`, `hds.gui.window_header`, `hds.library`, `hds.meta`, `hds.project_rename`, `hds.reqs`, `hds.yaml_writer` | R-ARCH-06, R-BOMR-10, R-UX-60, R-UX-61, R-UX-62, R-UX-63, R-UX-64, R-UX-65, R-HF-35, R-LIB-60, R-LIB-63, R-CHG-09, R-HELP-01, R-HELP-03, R-HOME-11, R-PEXP-06, R-VISE-13, R-HF-86, R-HF-87, R-HFF-01, R-HFF-09, R-HFF-21, R-HFF-29, R-HFF-55, R-HFF-62, R-A11Y-50, R-NET-07, R-NET-08, R-GAPF-17, R-SIG-12, R-A11Y-85, R-SIGREN-07, R-PARTUSE-07, R-CHKG-13, R-WALK-05, R-DOT-14, R-PERF-33, R-PATH-04, R-WIN42-02, R-E2EA-03, R-VIS10-26, R-E2ED-06, R-PERF-150, R-PERF-152, R-REC-03, R-REC-04, R-V645R-02 |
| `hds.gui.dialogs` | 62 | The small windows of the Workbench: their base `Dialog`, `TextDialog` and the helpers they share. | Texts, the document, the config folder | The base of the dialogs, the text window, the helpers of the dialogs | `hds`, `hds.adapter`, `hds.drc.parts`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.icons`, `hds.gui.message_box`, `hds.gui.recent`, `hds.gui.strings`, `hds.gui.text_view`, `hds.gui.theme`, `hds.gui.theme.tokens`, `hds.gui.window_header`, `hds.meta`, `hds.yaml_writer`, `wireviz` | R-CORE-30, R-ARCH-04, R-ARCH-05, R-ARCH-16, R-ARCH-17, R-OUT-02, R-GUI-06, R-GUI-09, R-GUI-16, R-DRC-01, R-CFG-01, R-CFG-04, R-OFF-03, R-TPLFIX-24, R-GUI-70, R-GUI-71, R-GUI-78, R-OUT-04, R-OUT-06, R-OUT-07, R-OUT-10, R-OUT-12, R-GUI-83, R-GUI-89, R-GUI-91, R-GUI-92, R-GUI-93, R-GUI-94, R-GUI-95, R-GUI-96, R-GUI-97, R-GUI-98, R-GUI-99, R-REL-04, R-LIB-35, R-RPT-01, R-RPT-05, R-VIS-03, R-VIS-04, R-UX-30, R-UX-34, R-UX-01, R-UX-02, R-UX-03, R-UX-04, R-UX-05, R-UX-06, R-EXC-04, R-MAT-06, R-HF-43, R-HF-21, R-LIB-60, R-LIB-61, R-LIB-62, R-LIB-63, R-VISC-08, R-HF-64, R-HF-50, R-A11Y-03, R-A11Y-09, R-A11Y-20, R-VISG-43, R-HFF-08, R-HFF-11, R-VISH-30, R-HFF-52, R-A11Y-55, R-GAPF-24, R-YAML-07, R-WALK-05, R-WALK-08, R-A11Y-100, R-A11Y-106, R-A11Y-114, R-CHKK-05, R-W422-04, R-VIS10-03, R-VIS10-05, R-VIS10-11, R-VIS10-20, R-REC-10 |
| `hds.gui.edit_commands` | 62 | The edit commands of the main window: add a splice or solder joint, split a wire, copy, cut and paste, group and ungroup wires, delete, select all, connect, undo and redo, zoom (a layer of `hds.gui.main_window.MainWindow`, see `hds.gui.window_base`). | The document, the selection, the clipboard | Harness edits: add, copy, cut, paste, group, delete, connect, undo, zoom | `hds.clipboard`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.edit_dialogs`, `hds.gui.harness_canvas_items`, `hds.gui.pin_table`, `hds.gui.project_commands`, `hds.gui.strings`, `hds.meta`, `hds.yaml_writer` | R-ARCH-06, R-OVW-09, R-TPLFIX-90, R-PLAN-56, R-BUD-12, R-MAT-07, R-TPLFIX-57, R-HF-29, R-HF-77, R-SJ-08, R-VISF-23, R-HFF-01, R-HKEY-02, R-HKEY-04, R-HFF-30, R-HFF-55, R-HFF-62, R-UPG-12, R-REC-15 |
| `hds.gui.edit_dialogs` | 62 | Six small windows of the Workbench: New harness, Find, Open example, Connect by signal names, Connect pins and Add solder joint. | The document, the selection, the examples | The New harness, Find, Open example, Connect by signal names and Connect pins windows; edits | `hds.drc.parts`, `hds.example_copy`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.lookup`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.wires_table`, `hds.signal_names`, `hds.vocabulary`, `hds.wires_io`, `hds.yaml_writer` | R-GUI-03, R-GUI-04, R-GUI-07, R-GUI-20, R-EX-06, R-CON-04, R-GUI-23, R-GUI-43, R-GUI-44, R-GUI-46, R-TYP-06, R-VIS-04, R-UX-23, R-UX-24, R-UX-25, R-UX-30, R-UX-31, R-SIG-05, R-MAT-07, R-UX-55, R-UX-56, R-UX-57, R-HF-18, R-HF-30, R-SJ-08, R-HFF-02, R-HFF-62, R-HFF-85, R-HFF-87, R-A11Y-50, R-A11Y-53, R-A11Y-55, R-A11Y-72, R-A11Y-96, R-HF-114, R-VIS10-06, R-VIS10-11 |
| `hds.gui.empty_cables` | 62 | The offer to remove a cable that an edit left without wires (REC-11). | The cables that moved wires left, the document | The question whether to remove a cable left without wires; its removal in one undo step | `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.yaml_writer` | R-REC-11 |
| `hds.gui.export_dialog` | 62 | The Export window: every output of the harness, written in a worker thread. | The document, the output folder | Exported files | `hds`, `hds.adapter`, `hds.config`, `hds.drc`, `hds.export`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.pdf_option`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.ods`, `hds.project_status`, `hds.provenance` | R-ARCH-16, R-OVW-12, R-HF-70, R-HF-71, R-HF-72, R-PDF-17, R-CLBL-16, R-VISF-31, R-VISG-41, R-VISG-44, R-VISG-45, R-HF-95, R-HFF-23, R-HFF-24, R-HFF-25, R-VISG-74, R-HFF-53, R-HFF-63, R-A11Y-53, R-A11Y-57, R-A11Y-72, R-GAPF-30, R-RETEST-08, R-CHKG-03, R-WALK-08, R-DOT-06, R-DOT-12, R-CHKH-04, R-CHKH-03, R-A11Y-110, R-A11Y-113, R-UPG-16, R-HF-116, R-V645S-05, R-V645U-01 |
| `hds.gui.file_commands` | 62 | The file commands of the main window: New, Open, Open recent, Save, Save As, Close, the lock files, the change on disk, the autosave copies and the copies of untitled work, the config folder of the open harness and its parts (a layer of `hds.gui.main_window.MainWindow`, see `hds.gui.window_base`). | Harness files, lock files, autosave copies, the config folder | New, Open, Save, Save As, Close; the parts and roles of the config | `hds.adapter`, `hds.block_harness`, `hds.block_tie`, `hds.blocks`, `hds.config`, `hds.file_names`, `hds.files`, `hds.gui.a11y`, `hds.gui.add_connector_dialog`, `hds.gui.carry_dialog`, `hds.gui.commands`, `hds.gui.crash_copies`, `hds.gui.dialogs`, `hds.gui.edit_dialogs`, `hds.gui.harness_canvas_items`, `hds.gui.icons`, `hds.gui.inspector_fields`, `hds.gui.pin_table`, `hds.gui.start_card`, `hds.gui.strings`, `hds.gui.tool_import_gui`, `hds.gui.untitled`, `hds.gui.window_base`, `hds.gui.yaml_words_note`, `hds.meta`, `hds.newer_files`, `hds.project_rename`, `hds.signal_names`, `hds.vocabulary`, `hds.yaml_writer` | R-ARCH-06, R-TPLFIX-45, R-MAT-07, R-TPLFIX-80, R-HF-44, R-HF-32, R-HF-33, R-HF-28, R-AIT-27, R-HF-65, R-HF-88, R-CLBL-07, R-BLD-44, R-HFF-09, R-HFF-31, R-HFF-40, R-HFF-41, R-HFF-86, R-HFF-88, R-DOCF-11, R-A11Y-53, R-GAPF-14, R-GAPF-28, R-YAML-06, R-YAML-07, R-CHKG-02, R-VISF-57, R-UPG-04, R-UPG-05, R-UPG-12, R-UPG-18, R-WIN42-06, R-E2EA-04, R-E2EA-05, R-E2EA-08, R-E2EA-10, R-E2EA-11, R-V645R-02, R-V645R-06, R-V645F4-05, R-V645F4-06, R-V645F4-07, R-V645F4-08 |
| `hds.gui.fill_count` | 62 | The count of the values still to fill in of the harnesses of a folder for the head of the System tab (`359 values to fill in`, roadmap R157). | The harnesses read for the status of the System tab, the config folder | The count of the values to fill in for the head, counted in a worker thread (R157) | `hds.adapter`, `hds.count_cache`, `hds.open_values` | R-FILL-08, R-GAPF-10, R-PERF-22, R-PERF-30, R-PERF-40, R-PERF-41, R-PERF-42, R-PERF-51, R-PERF-59, R-PERF-61, R-PERF-83, R-PERF-90, R-PERF-100, R-PERF-101, R-HF-102, R-PERF-123, R-PERF-170, R-PERF-171 |
| `hds.gui.gc_quiet` | 62 | Python's cycle collector and the data of a big project (LAG2-05, roadmap R225). | The number of harnesses of the open project, the head of its System tab | The objects of a big project out of the passes of Python's cycle collector while it is open (LAG2-05) | — | R-PERF-71, R-CHKI-02, R-PERF-124 |
| `hds.gui.go_to` | 62 | Edit > Go to… (Ctrl+P): one box that finds a harness, a block, a link, a subsystem, a connector of a harness or a requirement ID of the project and opens it (roadmap R76). | The harnesses, block diagram and requirements of the project folder | Edit > Go to…: an item found by name; Enter opens it or shows it on the System tab | `hds.block_outputs`, `hds.blocks`, `hds.device_pins`, `hds.drc`, `hds.give_way`, `hds.gui.command_search`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.strings`, `hds.meta`, `hds.part_uses`, `hds.pin_rows`, `hds.reqs`, `hds.signal_rows` | R-UX-60, R-UX-61, R-UX-62, R-UX-63, R-UX-64, R-UX-65, R-VISE-13, R-HF-87, R-DOCF-27, R-NET-08, R-SIG-11, R-SIG-12, R-CHKF-08, R-A11Y-85, R-PARTUSE-06, R-PARTUSE-07, R-PERF-23, R-PERF-24, R-CHKG-13, R-VISF-47, R-LINK-07, R-A11Y-107, R-PERF-150, R-PERF-172, R-PERF-174 |
| `hds.gui.go_to_warm` | 62 | Edit > Go to… made ready in a worker thread after the System tab read the harnesses of a big project (SPD-01). | The pins and harnesses of a big project folder, once the System tab read them | Nothing shown: Go to… ready in a worker while the window is not used | `hds.give_way`, `hds.gui.fill_count` | R-PERF-152, R-PERF-170, R-PERF-171, R-PERF-173 |
| `hds.gui.graphviz_check` | 62 | Tell whether Graphviz `dot` can draw. | The PATH | Whether Graphviz `dot` is installed | `hds.dot_limit`, `hds.dot_names`, `hds.gui.strings` | R-DOT-14, R-CHKH-13, R-PATH-04, R-WIN42-02 |
| `hds.gui.harness_arrange` | 62 | Arrange of the Harness tab (R104 TPL-20): where each block of the canvas goes, in three columns, as the connection overview places its boxes. | The document in the editor, the size of each block | The place of each block of the Harness tab: near end left, joints middle, far end right | `hds.harness_sides`, `hds.meta`, `hds.overview`, `hds.yaml_writer` | R-TPLFIX-90, R-TPLFIX-93, R-HKEY-03, R-V645B-02 |
| `hds.gui.harness_canvas` | 62 | The Harness tab: an open canvas with one block per connector and the wires between pins. | The document | The Harness tab; edits of the user | `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.fill_count`, `hds.gui.harness_arrange`, `hds.gui.harness_canvas_items`, `hds.gui.harness_canvas_sync`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.yaml_writer` | R-ARCH-04, R-ARCH-05, R-ARCH-34, R-GUI-05, R-GUI-12, R-GUI-15, R-TPLFIX-90, R-TPLFIX-91, R-TPLFIX-92, R-TPLFIX-94, R-PERF-02, R-GUI-24, R-GUI-40, R-GUI-42, R-GUI-43, R-GUI-44, R-GUI-47, R-GUI-48, R-GUI-76, R-GUI-83, R-GUI-85, R-GUI-87, R-VIS-07, R-UX-12, R-UX-16, R-UX-45, R-TPLFIX-80, R-CLBL-07, R-SJ-09, R-PIG-09, R-PERF-10, R-BLD-40, R-HKEY-01, R-HKEY-02, R-HKEY-03, R-HKEY-04, R-HKEY-05, R-HKEY-06, R-HKEY-07, R-VISH-02, R-A11Y-56, R-A11Y-70, R-PERF-59, R-V645B-02 |
| `hds.gui.harness_canvas_base` | 62 | The state of the Harness tab canvas and what every part of it needs: the items by name, the selection drawn, the Show filter, the routes of the wires (also round a splice or joint), the cable tags and the pin rows by zoom. | The document | The state of the canvas; the routes of the wires, the cable tags | `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.harness_arrange`, `hds.gui.harness_canvas_items`, `hds.gui.lookup`, `hds.gui.status_fields`, `hds.gui.strings`, `hds.yaml_writer` | R-ARCH-34, R-HKEY-07, R-A11Y-31, R-A11Y-37, R-VISH-01, R-A11Y-56, R-A11Y-61, R-WA-04, R-VIS10-14 |
| `hds.gui.harness_canvas_items` | 62 | The items of the Harness tab canvas (`hds.gui.harness_canvas`): the sizes, the pin dots and fields, the block of a connector and its label, the wire, the cable tag, the inline editor of a pin, and the geometry that tests a wire against a block (roadmap R108). | A connector, a wire, a cable of the document | The items of the canvas: blocks, pin dots and fields, wires, cable tags | `hds.colours`, `hds.config`, `hds.gui.commands`, `hds.gui.harness_canvas_base`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.theme.tokens`, `hds.yaml_writer` | R-ARCH-34, R-HKEY-06, R-PERF-86, R-PERF-92, R-VIS10-13 |
| `hds.gui.harness_canvas_sync` | 62 | The view and the sync of the Harness tab canvas (`hds.gui.harness_canvas`, roadmap R108): fit, zoom, the Show filter, Show in the canvas, the build from nothing (`rebuild`) and the sync of only what changed (`sync`), the places of the blocks and Arrange. | The document, its changes | The view of the canvas; the blocks and wires built and kept in sync | `hds.gui.harness_canvas_base`, `hds.gui.harness_canvas_items`, `hds.gui.lookup`, `hds.gui.strings`, `hds.meta`, `hds.yaml_writer` | R-ARCH-34, R-VISG-46, R-VISH-01, R-VISH-02, R-HFF-55, R-PERF-86, R-PERF-92 |
| `hds.gui.harness_fields` | 62 | Your own fields of the harnesses in the Workbench (roadmap R74). | The own fields of the harnesses (`harness_fields` of `config/types.json`) | Fields… of the Types window with Harness kinds chosen (R74) | `hds.gui.a11y`, `hds.gui.block_fields`, `hds.gui.dialogs`, `hds.gui.inspector_widgets`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.types_dialog`, `hds.types_edit`, `hds.vocabulary` | R-FLD-36, R-FLD-37, R-VISC-18, R-VISC-21, R-VISC-22, R-A11Y-52, R-VIS10-12 |
| `hds.gui.harness_reading` | 62 | The first reading of the harnesses of a big project for the status of the System tab, in a worker thread (roadmap R225). | The harnesses of a big project folder (`.yml`, `.meta.yaml`) and its block diagram | The harness views and their comparison with the diagram, read in a worker thread when the project opens (LAG2-01) | `hds.adapter`, `hds.block_verify`, `hds.blocks`, `hds.connection_list`, `hds.gui.fill_count`, `hds.gui.gc_quiet` | R-PERF-67, R-PERF-101, R-PERF-120, R-PERF-124 |
| `hds.gui.icd_dialog` | 62 | The window Check against ICD: the harness against an ICD wire list or a KiCad netlist. | The document, an ICD wire list or a KiCad netlist | The differences in the window | `hds.config`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.lookup`, `hds.gui.strings`, `hds.verify_icd` | R-ARCH-16, R-WALK-08 |
| `hds.gui.icons` | 62 | The icons of the Workbench (the icon set of HDS 5.3): vector icons painted with QPainter. | The theme | Icons | `hds.gui.theme` | R-GUI-84, R-GUI-88, R-BLK-60, R-VIS-13, R-VIS-17, R-POL-06, R-BLK-84, R-VIS10-04, R-VIS10-15 |
| `hds.gui.import_list_dialog` | 62 | The question before a list is read back into the block diagram (Diagram > Import list…, roadmap R62): the list of the changes (`hds.block_import.ListImport.lines`) first, then **Apply changes** or **Cancel**. | The changes of an import of a list (`hds.block_import`) | The window with the changes: Remove what the file does not list, Apply changes or Cancel | `hds.block_import`, `hds.gui.a11y`, `hds.gui.block_dialogs`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme` | R-BLIST-06, R-BLIST-08, R-VISB-01, R-VISB-07, R-HFF-04, R-VIS10-10 |
| `hds.gui.inspector` | 62 | The panel on the right: it edits what is selected. | The selection, the document | The panel on the right; edits | `hds.blocks`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.inspector_fields`, `hds.gui.inspector_sections`, `hds.gui.inspector_widgets`, `hds.gui.pin_table`, `hds.gui.strings`, `hds.gui.theme`, `hds.vocabulary` | R-ARCH-04, R-ARCH-05, R-ARCH-54, R-ARCH-55, R-GUI-06, R-GUI-08, R-GUI-16, R-GUI-17, R-GUI-18, R-GUI-19, R-TPLFIX-45, R-FACE-06, R-FACE-08, R-FACE-09, R-TPLFIX-04, R-PLAN-04, R-GUI-23, R-GUI-24, R-GUI-48, R-GUI-52, R-GUI-53, R-GUI-56, R-CFG-08, R-PLAN-58, R-GUI-72, R-GUI-73, R-GUI-74, R-GUI-86, R-GUI-88, R-ACC-01, R-BLK-29, R-REQ-08, R-PRJ-37, R-TYP-06, R-TYP-09, R-VIS-05, R-UX-11, R-UX-13, R-UX-14, R-UX-15, R-REN-08, R-EXC-06, R-BLD-30, R-FLD-36, R-VISC-22, R-SJ-09, R-TPLFIX-32, R-PIG-09, R-TPLFIX-62, R-A11Y-07, R-VISF-10, R-VISF-26, R-HKEY-05, R-A11Y-42, R-HFF-30, R-HFF-60, R-PERF-80, R-PERF-92, R-WA-05, R-VIS10-12, R-REC-10 |
| `hds.gui.inspector_base` | 62 | The lowest layer of the Inspector (`hds.gui.inspector`, roadmap R132): its state, the selection it reads, the keyboard focus it keeps over a rebuild, the values it shows (`refresh`) and the edits it takes (`set_value`, one undo step each), and the keys of its fields that the window must not take (`_FieldKeys`). | The selection, the document | The state of the panel on the right; the values shown, the edits taken | `hds.blocks`, `hds.gui.a11y`, `hds.gui.cell_table`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.empty_cables`, `hds.gui.harness_fields`, `hds.gui.icons`, `hds.gui.inspector_fields`, `hds.gui.inspector_widgets`, `hds.gui.lookup`, `hds.gui.metadata`, `hds.gui.pin_face_view`, `hds.gui.pin_table`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.vocabulary`, `hds.yaml_writer` | R-ARCH-54, R-ARCH-55, R-BUD-11, R-VISG-97, R-HFF-60, R-HFF-86, R-HFF-93, R-PERF-80, R-PROP-22, R-UPG-12, R-UPG-14, R-HF-110, R-HF-111, R-REC-11, R-REC-17, R-V645B-02 |
| `hds.gui.inspector_fields` | 62 | The fields of the Inspector (`hds.gui.inspector`) and what an edit of one does: the field of each key (`Field`, its choices, number or list), the fields of a connector, pin, wire, cable, splice and the harness with their tips, and the writes of a value into the sidecar (`set_connector_meta`, `set_harness_meta`, `set_pin_meta`) or the `.yml` (`_EDITS`, by kind of selection). | A key of the selection, a typed value, the document | The field of each key with its choices and tip; a value written to the sidecar or `.yml` | `hds.gui.commands`, `hds.gui.metadata`, `hds.gui.strings`, `hds.meta`, `hds.yaml_writer` | R-ARCH-54, R-VISG-98, R-PROP-16, R-PROP-22, R-REC-10, R-REC-12, R-V645B-02 |
| `hds.gui.inspector_sections` | 62 | The middle layer of the Inspector (`hds.gui.inspector`, roadmap R132): the fields, tables and buttons it builds for a selection, on `hds.gui.inspector_base.InspectorBase`. | The selection, the document | The fields, tables and buttons of the panel on the right | `hds.adapter`, `hds.drawn_texts`, `hds.drc`, `hds.gui.cell_table`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.harness_fields`, `hds.gui.inspector_base`, `hds.gui.inspector_fields`, `hds.gui.inspector_widgets`, `hds.gui.metadata`, `hds.gui.pin_face_view`, `hds.gui.pin_table`, `hds.gui.strings`, `hds.gui.theme`, `hds.yaml_writer` | R-ARCH-54, R-ARCH-55, R-BUD-11, R-VISG-99, R-A11Y-62, R-PERF-86, R-VIS10-12, R-REC-12, R-REC-17, R-V645F4-04, R-V645V-03 |
| `hds.gui.inspector_widgets` | 62 | The widgets that the Inspector (`hds.gui.inspector`) builds its fields with: a note as tall as its text (`FitNote`), a button and a choice box that cut a long text with an ellipsis (`ElidedButton`, `ElidedCombo`), the choice editor of a table cell (`ChoiceDelegate`), and the wrapped labels and button rows of its form (roadmap R132). | A text, the width of the panel | Notes as tall as their text, buttons and choices cut with an ellipsis, a cell choice | `hds.gui.cell_table`, `hds.gui.theme` | R-ARCH-54, R-A11Y-49, R-HFF-89, R-VIS10-12 |
| `hds.gui.kicad_import_dialog` | 62 | The import of a device from a KiCad netlist (`KicadImportDialog`): the connectors that go off the board ticked, the device name, the pins as they are mapped, the ticked connectors written. | A KiCad netlist, `config/library.json` | The KiCad import window; the ticked connectors written as a device | `hds.config`, `hds.gui.device_window_base`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme`, `hds.library`, `hds.meta` | R-ARCH-61, R-ARCH-62 |
| `hds.gui.library_offer` | 62 | A library folder chosen in Insert > Devices… or in the Connector library window becomes the library of the project when the person says so (WALK-04): one question, then `library.folder` in `library.json` of the config folder of the project (the folder the rules use, else `config/` in the project folder), written as a path relative to that folder, as the rules read it. | A library folder chosen in Devices or Connector library, the config folder of the project | One question, then library.folder in library.json of the project (WALK-04) | `hds.config`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings` | R-WALK-05 |
| `hds.gui.library_users` | 62 | Where a library entry is used in the project, and its update in every harness (R68). | The library, the harnesses of the project folder, the document | The Used in line of the library window; the update list with ticks; written harnesses | `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme`, `hds.library`, `hds.library_users`, `hds.yaml_writer` | R-LIB-76, R-LIB-77, R-VISC-19, R-HF-65, R-VISF-22 |
| `hds.gui.library_window` | 62 | The connector library window of the Workbench (`hds.library`). | A connector library folder, the document, the selection | The library window; added connectors; library entries | `hds.config`, `hds.drc`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.inspector_fields`, `hds.gui.library_offer`, `hds.gui.library_users`, `hds.gui.strings`, `hds.gui.theme`, `hds.library`, `hds.library_users`, `hds.meta`, `hds.yaml_writer` | R-LIB-02, R-GUI-25, R-GUI-45, R-LIB-33, R-LIB-41, R-VIS-06, R-UX-34, R-HF-26, R-HF-27, R-LIB-76, R-LIB-77, R-LIB-84, R-LIB-85, R-A11Y-72, R-YAML-05, R-WALK-05, R-UPG-14 |
| `hds.gui.link_check_job` | 62 | The check of the harnesses for Pins of a link in a worker thread (CHKH-11). | The block diagram and the read-only harness views of the folder | The check behind Pins of a link, made in a worker thread after a saved harness (CHKH-11) | `hds.adapter`, `hds.blocks`, `hds.link_pins` | R-CHKH-11 |
| `hds.gui.link_pins_window` | 62 | The window **Pins of IF-5…** of the System tab (roadmap R202): the as-built pin table of one link of the block diagram, as the harnesses of the folder build it (`hds.link_pins`). | The pins of a link (`hds.link_pins`), read again when it shows | Pins of IF-5…: per model, a filtered list; Enter opens the harness with the wire selected | `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.link_pins` | R-LINK-07, R-LINK-08, R-A11Y-96, R-CHKH-11, R-A11Y-106, R-A11Y-108, R-A11Y-109, R-CHKI-03, R-A11Y-122 |
| `hds.gui.lookup` | 62 | Look-ups on the document for the Workbench; they only read it. | The document | Found items, the items of a finding, filter choices, signal matches | `hds.block_outputs`, `hds.block_ports`, `hds.blocks`, `hds.drc`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.strings`, `hds.meta`, `hds.signal_names`, `hds.yaml_writer` | R-GUI-03, R-GUI-05, R-GUI-06, R-GUI-07, R-GUI-09, R-CON-01, R-CON-02, R-CON-03, R-CFG-07, R-TPLFIX-75, R-SIG-05, R-UX-53, R-UX-54, R-HF-18, R-FLD-12, R-PERF-07, R-HF-30, R-HFF-61, R-A11Y-50, R-A11Y-61 |
| `hds.gui.main_window` | 62 | The main window of the Workbench. | The document, the layers of the window | The window: its widgets, signals, title, status bar and tabs | `hds.connection_list`, `hds.device_pins`, `hds.git_author`, `hds.gui.a11y`, `hds.gui.appicon`, `hds.gui.commands`, `hds.gui.crash_copies`, `hds.gui.file_commands`, `hds.gui.fill_count`, `hds.gui.go_to`, `hds.gui.go_to_warm`, `hds.gui.graphviz_check`, `hds.gui.harness_canvas`, `hds.gui.icons`, `hds.gui.inspector`, `hds.gui.overview_view`, `hds.gui.pin_matrix_tab`, `hds.gui.pin_table`, `hds.gui.preview_pane`, `hds.gui.recent`, `hds.gui.start_card`, `hds.gui.status_fields`, `hds.gui.strings`, `hds.gui.system_tab`, `hds.gui.theme`, `hds.gui.untitled`, `hds.gui.window_actions`, `hds.gui.window_base`, `hds.gui.wires_table`, `hds.provenance`, `hds.vocabulary` | R-CORE-07, R-ARCH-06, R-ARCH-08, R-GUI-02, R-GUI-04, R-GUI-05, R-GUI-08, R-GUI-10, R-GUI-16, R-GUI-19, R-TPLFIX-45, R-GUI-20, R-EX-06, R-FILE-03, R-FILE-05, R-OVW-09, R-LIB-02, R-GUI-21, R-GUI-23, R-GUI-24, R-GUI-25, R-GUI-40, R-GUI-41, R-GUI-42, R-GUI-43, R-GUI-44, R-GUI-46, R-GUI-50, R-GUI-54, R-GUI-56, R-CFG-08, R-GUI-70, R-GUI-71, R-GUI-73, R-GUI-75, R-GUI-76, R-GUI-77, R-GUI-80, R-GUI-82, R-GUI-84, R-GUI-85, R-GUI-87, R-GUI-91, R-GUI-93, R-GUI-95, R-BLK-10, R-BLK-25, R-BLK-27, R-BLK-28, R-BLK-29, R-RPT-01, R-TYP-06, R-STD-04, R-BLK-60, R-BLK-61, R-BLK-62, R-BLK-63, R-VIS-05, R-VIS-08, R-BLK-64, R-BLK-65, R-BLK-72, R-UX-31, R-UX-32, R-UX-33, R-VIS-17, R-UX-10, R-UX-12, R-UX-14, R-UX-15, R-UX-16, R-UX-42, R-UX-43, R-UX-48, R-UX-49, R-UX-50, R-UX-51, R-UX-45, R-UX-47, R-HOME-02, R-HOME-03, R-HOME-05, R-HOME-07, R-HOME-08, R-POL-03, R-POL-04, R-POL-07, R-POL-08, R-POL-09, R-AIT-02, R-SIG-05, R-REN-08, R-REN-09, R-LIB-53, R-REQ-30, R-UX-55, R-UX-56, R-UX-57, R-HF-15, R-HF-08, R-HF-09, R-HF-10, R-HF-69, R-HF-58, R-HF-59, R-HELP-01, R-HOME-11, R-BLD-33, R-A11Y-10, R-HKEY-04, R-A11Y-40, R-HFF-38, R-HFF-93, R-HFF-94, R-A11Y-74, R-GAPF-28, R-A11Y-80, R-WALK-19, R-INST-07, R-INST-08, R-CHKH-06, R-REV-03, R-PERF-59, R-PERF-82, R-UPG-18, R-HF-100, R-PERF-123, R-WIN42-02, R-WIN42-06, R-VIS10-01, R-VIS10-12, R-PERF-152, R-REC-17, R-PERF-173, R-PERF-174 |
| `hds.gui.manual_window` | 62 | Help > User manual (F1): the user manual inside the Workbench (roadmap R75). | The pages of `hds.manual`, the tab or window where F1 was pressed | Help > User manual: the contents, the search and the page; a copied web address | `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.text_view`, `hds.gui.theme`, `hds.manual` | R-OFF-03, R-HELP-01, R-HELP-03, R-HELP-04, R-HELP-05, R-HELP-06, R-HELP-07, R-HELP-08, R-VISE-18, R-VISE-19, R-VISE-20, R-HF-86, R-HFF-01, R-HFF-08, R-HFF-22, R-VISG-60, R-VISG-61, R-VISG-62, R-DOC-98, R-W422-01 |
| `hds.gui.menu_search` | 62 | Type-ahead in an open menu (HF7-12, decision D7; first promised by A11Y-13). | The letters typed in an open menu | The entry that starts with them made active (not run, no submenu opened) | `hds.gui.a11y`, `hds.gui.strings` | R-HFF-37, R-BLD-58, R-HFF-50, R-HF-117 |
| `hds.gui.message_box` | 62 | The message and question box of the Workbench (HF6-14, VIS10-16): modal to its own window, with the line icons of the theme in place of Qt's stock bitmaps. | The kind, text and buttons of a message or a question | The box, modal to its own window, with the line icon of its kind | `hds.gui.icons` | R-V645V-01 |
| `hds.gui.metadata` | 62 | The WireViz `metadata` block of the `.yml` file, as the Inspector edits it. | The document, the HTML templates of WireViz | The WireViz metadata of the `.yml`, edited | `hds.adapter`, `hds.gui.strings`, `hds.yaml_writer`, `wireviz` | R-GUI-18, R-EXC-06, R-VISG-97, R-VISG-98, R-VISG-99 |
| `hds.gui.new_device_dialog` | 62 | The window of a whole device (`NewDeviceDialog`, New device… and Edit device… of the devices window): its name, the table of its connectors and the pins of the selected one, saved to the library; and what changed on the disk while it was open (`device_changes`, `changes_text`). | A device of the library, the device file on the disk | The window of a whole device: its connectors and pins; the device file (new or edited) | `hds.gui.a11y`, `hds.gui.cell_table`, `hds.gui.device_window_base`, `hds.gui.dialogs`, `hds.gui.inspector_fields`, `hds.gui.strings`, `hds.gui.theme`, `hds.library`, `hds.library_users`, `hds.meta` | R-ARCH-61, R-ARCH-62, R-VISH-20, R-A11Y-59, R-GAPF-19, R-PROP-16, R-PROP-22, R-UPG-14, R-REC-16 |
| `hds.gui.overview_view` | 62 | The connection overview on the Harness tab (roadmap R102): View > Connection overview shows it in place of the wire canvas, and the same entry shows the canvas again. | The document in the editor (through the adapter), the config folder, the selection | The connection overview on the Harness tab; the wires or connector selected by a click | `hds.adapter`, `hds.config`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.overview` | R-OVW-09, R-OVW-10, R-OVW-11, R-VISG-30, R-VISG-31, R-TPLFIX-06, R-VISF-16, R-VISF-28, R-A11Y-06, R-A11Y-34, R-VISG-91 |
| `hds.gui.part_list_dialog` | 62 | Parts list… of the Config window: add, change and remove one part of `parts.json` (REC-06). | parts.json of the config folder | One part added, changed or removed in parts.json, with its source | `hds.config`, `hds.drc.parts`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme` | R-REC-05, R-REC-06, R-V645V-04 |
| `hds.gui.pdf_option` | 62 | The tick *PDF for print* and its paper (roadmap R91) of the Export and Export project windows: off by default; the choice is remembered (QSettings `export/pdf`, `export/pdf_paper`). | The remembered choice (QSettings) | The tick PDF for print and its paper of the export windows (R91) | `hds.export`, `hds.gui.recent`, `hds.gui.strings`, `hds.harness_pdf`, `hds.overview_pdf` | R-TPLFIX-85, R-PEXP-07, R-PDF-17, R-CLBL-16, R-VISF-31, R-VISG-44, R-VISG-45, R-VISF-01, R-DOCF-22, R-HF-116 |
| `hds.gui.pin_face_view` | 62 | The pin face of a connector in the Inspector (roadmap R101). | The document (the sidecar rows, subtype, signals, roles, wires), the selection | The pin face of a connector in the Inspector; a pin selection | `hds.adapter`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.lookup`, `hds.gui.recent`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.theme.tokens`, `hds.meta`, `hds.overview`, `hds.pin_face`, `hds.pin_rows` | R-FACE-04, R-FACE-06, R-FACE-07, R-FACE-08, R-FACE-09, R-VISG-32, R-TPLFIX-10, R-FACE-10, R-A11Y-07, R-A11Y-08, R-VISF-03, R-VISF-26, R-A11Y-54, R-A11Y-71, R-A11Y-80, R-A11Y-83 |
| `hds.gui.pin_matrix_tab` | 62 | The Pin matrix tab: the quick review table of the harness, read only. | The document | The Pin matrix tab: the quick review table | `hds.adapter`, `hds.gui.a11y`, `hds.gui.cell_table`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.fill_count`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.pin_matrix`, `hds.yaml_writer` | R-GUI-50, R-GUI-51, R-GUI-56, R-UX-27, R-A11Y-01, R-A11Y-41, R-PERF-81, R-VIS10-09, R-V645V-05 |
| `hds.gui.pin_table` | 62 | The pin table of one connector: in the Inspector when one connector is selected (`PinTablePanel`), and in a larger window that the button "Pin table…" of the Inspector opens (`PinTableDialog`, the same panel). | The document, pasted cells | The pin table of a connector (Inspector and window); edits | `hds.gui.a11y`, `hds.gui.cell_table`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.inspector_fields`, `hds.gui.lookup`, `hds.gui.strings`, `hds.meta`, `hds.pin_words`, `hds.yaml_writer` | R-GUI-19, R-TPLFIX-44, R-TPLFIX-45, R-TPLFIX-43, R-GUI-24, R-GUI-52, R-CFG-08, R-UX-26, R-A11Y-01, R-VISF-15, R-HF-99, R-HFF-46, R-HF-111 |
| `hds.gui.plan_reading` | 62 | The written test results of the plans of the harnesses of a folder for the head of the System tab (`Tests: 12 of 40 rows filled in, in 2 of 14 plans`, roadmap R49), read beside the window when there are many (LAG-04). | The harnesses read for the status of the System tab, their plans (`.ods`), the config folder | The written test results of the plans for the head, read in a worker thread when there are many (LAG-04) | `hds.adapter`, `hds.config`, `hds.gui.fill_count`, `hds.ods` | R-PERF-51, R-PERF-59 |
| `hds.gui.preferences` | 62 | The preferences of the person on this computer (Edit > Preferences…), kept in the settings file of the Workbench (`hds.gui.recent.settings`), never in a project. | The settings file of the Workbench | The colour scheme, text size and name of the person on this computer | `hds.gui.recent`, `hds.gui.theme`, `hds.gui.theme.manager` | R-PREF-02, R-PREF-03, R-PREF-04, R-PREF-06 |
| `hds.gui.preferences_dialog` | 62 | Edit > Preferences… (`Ctrl+,`): the preferences of the person on this computer (`hds.gui.preferences`), in one window with no OK or Apply: each change is saved and shown at once, as the edits of the System tab are. | The preferences, the team standards folder, the row to learn of the start card | Preferences saved and shown at once (Edit > Preferences…) | `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.preferences`, `hds.gui.recent`, `hds.gui.standards_dialog`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.theme.manager`, `hds.gui.untitled` | R-PREF-01, R-PREF-05, R-PREF-06 |
| `hds.gui.preview_pane` | 62 | The Preview tab: the WireViz diagram of the document, drawn by `wireviz.parse()`. | The document | The Preview tab: the SVG of `wireviz.parse()` | `hds.dot_limit`, `hds.drawn_texts`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.fill_count`, `hds.gui.graphviz_check`, `hds.gui.icons`, `hds.gui.strings`, `hds.gui.theme`, `wireviz.wireviz` | R-CORE-01, R-CORE-30, R-BLD-16, R-GUI-81, R-UX-50, R-POL-05, R-HFF-38, R-A11Y-73, R-A11Y-80, R-DOT-01, R-DOT-08, R-DOT-13, R-DOT-14, R-PATH-04, R-PERF-52, R-PERF-53, R-PERF-82, R-PERF-83, R-PERF-91, R-VIS10-02, R-E2EC-04 |
| `hds.gui.project_commands` | 62 | The project of the main window: the block diagram of its folder on the System tab, a new harness from links of the diagram, and the examples (a layer of `hds.gui.main_window.MainWindow`, see `hds.gui.window_base`). | The project folder, its block diagram, the examples | The System tab of a folder; a new harness from links; an example copy | `hds.blocks`, `hds.example_copy`, `hds.files`, `hds.gui.block_editor`, `hds.gui.block_editor_base`, `hds.gui.check_dialog`, `hds.gui.config_dialog`, `hds.gui.device_window`, `hds.gui.edit_dialogs`, `hds.gui.file_commands`, `hds.gui.inspector_fields`, `hds.gui.recent`, `hds.gui.strings`, `hds.gui.types_dialog`, `hds.gui.window_base`, `hds.yaml_writer` | R-ARCH-06, R-HF-76, R-HF-58, R-HF-59, R-HF-87, R-HFF-11, R-HFF-10, R-HFF-29, R-WALK-12, R-CHKH-06, R-PATH-08, R-A11Y-114, R-PERF-54, R-UPG-11, R-V645R-02 |
| `hds.gui.project_diff_dialog` | 62 | The window File > Changes in the project since… (roadmap R181): one list of what changed in the project folder since a Git tag, branch or commit (`hds.project_diff`), made in a worker thread (PERF-02), and Export… for the review board or the delivery note. | The project folder, a typed or chosen Git revision | What changed in the project since the revision; its export (`.ods`, `.csv`, `.txt`) | `hds.git_show`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme`, `hds.project_diff` | R-USE-15, R-PRJDIFF-08, R-CHKG-10, R-A11Y-91, R-A11Y-93, R-PERF-29, R-VISF-58, R-WALK-18, R-VIS10-06 |
| `hds.gui.project_export_dialog` | 62 | The window File > Export project…: every harness of a project folder exported in one step (`hds.project_export`, the same as `export --project`, roadmap R88). | A project folder | The outputs of the ticked harnesses (`hds.project_export`); one summary | `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.pdf_option`, `hds.gui.strings`, `hds.gui.theme`, `hds.project_export` | R-HF-85, R-PEXP-06, R-PEXP-07, R-PEXP-08, R-PEXP-09, R-PEXP-10, R-PDF-17, R-CLBL-16, R-CLBL-18, R-VISG-44, R-VISG-47, R-VISD-03, R-VISD-04, R-VISD-05, R-VISD-17, R-VISD-16, R-HFF-38, R-VISG-70, R-VISG-71, R-VISG-73, R-HFF-58, R-DOCF-27, R-A11Y-52, R-A11Y-53, R-A11Y-58, R-A11Y-72, R-DOT-07, R-DOT-12, R-A11Y-110, R-PERF-161, R-V645S-06 |
| `hds.gui.project_parts_dialog` | 62 | Design > Parts of the project…: the BOM step of roadmap R99. | A project folder, the open harness, the parts list of the project | The part numbers in use (Design > Parts of the project…); after the list of changes, the harness files that use a replaced part (each with its `.bak`), the open harness in one undo step | `hds.adapter`, `hds.config`, `hds.connection_list`, `hds.drc.parts`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.part_replace`, `hds.project_parts` | R-TPLFIX-40, R-BOMR-10, R-BOMR-11, R-VISF-27, R-HFF-11, R-HFF-27, R-HFF-71, R-A11Y-52, R-VIS10-06 |
| `hds.gui.proposal_dialog` | 62 | Propose harnesses… of the System tab (roadmap R222): the goals in their order, the box connectors to choose, the proposed harnesses with why their links are together, the score, and Compare…. | The block diagram, the facts of its folder (`hds.proposal.read_facts`), the person's goals and changes | Propose harnesses…: the proposal worked out in a worker thread, Compare…, the rows to create | `hds`, `hds.block_harness`, `hds.blocks`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.strings`, `hds.gui.theme`, `hds.proposal` | R-USE-20, R-PROP-06, R-PROP-07, R-PROP-09, R-PROP-10, R-PROP-11, R-PROP-12, R-PROP-14, R-PROP-20, R-PROP-23, R-PROP-24, R-PROP-26, R-PROP-27, R-PROP-28, R-PROP-29, R-PROP-30, R-UPG-14, R-A11Y-123, R-A11Y-124, R-A11Y-125, R-A11Y-126, R-VISF-59, R-VISF-60, R-VISF-62, R-PROP-32, R-PROP-33, R-PROP-34, R-PROP-35, R-PROP-36, R-CHKK-04, R-WIN42-01, R-WIN42-07, R-W422-05, R-VIS10-05, R-VIS10-15, R-REC-22 |
| `hds.gui.recent` | 62 | The list of the files that the Workbench opened or saved last (File > Open recent and the start card), kept with `QSettings`. | The settings of the Workbench | The list of recent files and the pins | `hds.gui.strings` | R-GUI-04, R-HOME-03, R-PATH-08, R-VAL3-15 |
| `hds.gui.report_dialog` | 62 | The window File > Project report…: the project report of a folder, written in a worker thread. | A project folder | The project report (`.ods`) | `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme`, `hds.mate_sheet`, `hds.ods`, `hds.project_report` | R-ARCH-16, R-HF-87, R-A11Y-53, R-A11Y-57, R-A11Y-81, R-PERF-27, R-VAL3-11 |
| `hds.gui.requirements_dialog` | 62 | Design > Requirements…: the known requirement IDs of the project in the Workbench (example gap G5). | `config/requirements.csv` of the config folder | The Requirements window (Design > Requirements…); the file saved at each change, with its `.bak` | `hds.gui.a11y`, `hds.gui.carry_dialog`, `hds.gui.cell_table`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.project_rename`, `hds.reqs` | R-REQ-30, R-REQ-31, R-HF-13, R-HF-34, R-HFF-31 |
| `hds.gui.retest_dialog` | 62 | The window File > Retest list… (roadmap R168): which tests to repeat after a change, from the filled-in plan of the harness against the harness in the editor (`hds.ods.retest`). | The harness in the editor, its filled-in plan | The tests to repeat after a change; the retest list (`.ods`) | `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.strings`, `hds.gui.theme`, `hds.ods` | R-RETEST-07, R-A11Y-84, R-VISF-51 |
| `hds.gui.signal_rename_dialog` | 62 | Edit > Rename signal… (roadmap R179): rename a signal in every harness of the project folder. | A project folder, the open harness, the old and the new name of a signal | Edit > Rename signal…: the places first; the harness files written as one step, the open harness in one undo step | `hds.files`, `hds.gui.a11y`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.gui.theme`, `hds.meta`, `hds.ods`, `hds.signal_rename`, `hds.yaml_writer` | R-USE-15, R-SIGREN-07, R-SIGREN-08, R-CHKG-03, R-CHKG-01, R-CHKG-02, R-CHKG-04, R-CHKG-05, R-A11Y-90, R-A11Y-92, R-PERF-31, R-PERF-32, R-PERF-33, R-CHKH-01 |
| `hds.gui.standards_dialog` | 62 | Team standards (Design > Team standards…): save the config folder of the project as a standard of the team, or start a config folder from one (`hds.standards`). | The standards folder, the config folder of the project | Team standards saved or applied (Design > Team standards…) | `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.recent`, `hds.gui.strings`, `hds.standards` | R-USE-20, R-STD-04, R-VIS-04, R-HF-86, R-A11Y-52, R-HF-112, R-HF-113, R-VIS10-11 |
| `hds.gui.start_card` | 62 | The home screen of the Workbench: the start card on the empty Harness tab. | The recent and pinned files, their dates on the disk, the kept work, the examples, the config folder, library and block diagram of the folder of the selected file | The home screen on the empty Harness tab: the rows that open the last work | `hds.adapter`, `hds.blocks`, `hds.config`, `hds.files`, `hds.gui.a11y`, `hds.gui.appicon`, `hds.gui.icons`, `hds.gui.recent`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.theme.tokens`, `hds.gui.untitled`, `hds.meta`, `hds.yaml_writer` | R-HOME-01, R-HOME-02, R-HOME-03, R-HOME-04, R-HOME-05, R-HOME-06, R-HOME-07, R-HF-88, R-HOME-10, R-HOME-11, R-HOME-12, R-DOC-25, R-VISE-02, R-VISE-14, R-VISE-15, R-DOCF-28, R-WALK-01, R-CHKH-06, R-PATH-04, R-A11Y-127, R-REC-20, R-V645F4-05 |
| `hds.gui.status_fields` | 62 | The permanent fields at the right of the status bar (POL-06): the mode while one is on (Wire mode, Link mode), what is selected ("2 connectors, 3 wires selected") and the zoom ("100 %"). | The selection, the mode and the zoom of the tab that shows | The permanent fields of the status bar | `hds.gui.commands`, `hds.gui.strings`, `hds.gui.theme` | R-POL-09 |
| `hds.gui.strings` | 62 | Every text that the Workbench shows: window titles, menus, buttons, labels, tooltips, place holders, status bar messages, undo texts and the texts of the question boxes. | — | Every text that the Workbench shows | — | R-GUI-14, R-GUI-17, R-TPLFIX-44, R-EX-06, R-TPLFIX-04, R-TPLFIX-90, R-CON-04, R-TPLFIX-70, R-GUI-30, R-GUI-33, R-GUI-46, R-GUI-56, R-CFG-08, R-PLAN-58, R-PLAN-59, R-TPLFIX-24, R-DRC-33, R-GUI-71, R-GUI-72, R-GUI-74, R-GUI-75, R-GUI-86, R-GUI-91, R-GUI-99, R-LIB-41, R-ACC-01, R-REQ-08, R-REQ-18, R-RPT-01, R-RPT-05, R-BLK-53, R-PRJ-37, R-VIS-06, R-UX-24, R-UX-03, R-UX-48, R-BLK-75, R-POL-07, R-BLK-88, R-BLK-91, R-BLK-95, R-AIT-07, R-AIT-12, R-AIT-13, R-AIT-14, R-RED-05, R-RED-16, R-SUB-08, R-TPLFIX-57, R-TPLFIX-58, R-UX-53, R-HF-14, R-HF-03, R-HF-43, R-HF-80, R-VIEW-05, R-HF-34, R-HF-35, R-HF-36, R-HF-21, R-HF-39, R-PDF-06, R-LIB-60, R-LIB-76, R-LINE-08, R-LINE-09, R-AIT-26, R-MULTI-04, R-VISG-02, R-VISG-03, R-VIEW-11, R-VIEW-22, R-VISC-17, R-HF-69, R-HF-56, R-HF-57, R-VISB-11, R-VISB-16, R-PEXP-06, R-PEXP-07, R-PEXP-08, R-PEXP-09, R-PEXP-10, R-PASTE-02, R-CLBL-22, R-SJ-08, R-TPL-07, R-TPLFIX-32, R-KEY-01, R-KEY-07, R-TPLFIX-62, R-VISF-31, R-VISF-16, R-A11Y-03, R-A11Y-05, R-A11Y-06, R-A11Y-07, R-A11Y-08, R-A11Y-10, R-A11Y-11, R-A11Y-19, R-VISG-41, R-VISG-44, R-VISG-45, R-VISG-47, R-VISD-06, R-VISD-07, R-VISD-08, R-VISD-05, R-VISF-14, R-VISF-15, R-VISF-19, R-VISF-22, R-VISF-23, R-VISF-29, R-VISD-17, R-VISD-16, R-VISE-12, R-VISE-15, R-VISE-19, R-VISE-24, R-VISF-03, R-VISF-26, R-HKEY-01, R-HKEY-07, R-HKEY-08, R-A11Y-36, R-A11Y-38, R-A11Y-39, R-A11Y-40, R-HFF-32, R-HFF-27, R-HFF-20, R-HFF-30, R-VISH-30, R-VISH-33, R-VISH-34, R-VISH-12, R-VISG-94, R-VISG-66, R-VISG-91, R-HFF-46, R-HFF-40, R-HFF-41, R-HFF-50, R-HFF-56, R-HFF-57, R-HFF-51, R-HFF-55, R-HFF-53, R-HFF-60, R-HFF-61, R-HFF-58, R-HFF-63, R-HFF-84, R-HFF-85, R-HFF-86, R-HFF-71, R-HFF-78, R-HFF-79, R-HFF-80, R-DOCF-10, R-DOCF-21, R-DOCF-25, R-DOCF-26, R-DOCF-47, R-LIB-84, R-A11Y-50, R-A11Y-60, R-A11Y-61, R-A11Y-62, R-A11Y-63, R-A11Y-65, R-VIEW-29, R-A11Y-72, R-GAPF-19, R-GAPF-27, R-GAPF-30, R-A11Y-81, R-A11Y-83, R-BOUND-08, R-CHKF-04, R-CHKF-05, R-CHKF-11, R-CHKF-13, R-A11Y-84, R-CHKF-14, R-A11Y-85, R-SIGREN-07, R-PARTUSE-06, R-CHKG-10, R-A11Y-91, R-CHKG-01, R-CHKG-02, R-CHKG-05, R-CHKG-13, R-A11Y-90, R-A11Y-92, R-VISF-41, R-VISF-46, R-VISF-57, R-VISF-58, R-WALK-13, R-WALK-18, R-UPG-04, R-DOT-06, R-DOT-07, R-DOT-08, R-DOT-13, R-DOT-14, R-PERF-32, R-CHKH-01, R-CHKH-06, R-CHKH-08, R-A11Y-108, R-REV-02, R-PERF-81, R-PROP-30, R-CHKI-03, R-CREDIT-03, R-CHKI-06, R-HF-111, R-HF-112, R-HF-113, R-A11Y-123, R-A11Y-124, R-A11Y-126, R-A11Y-128, R-VISF-59, R-VISF-63, R-PROP-36, R-CHKK-02, R-CHKK-03, R-WIN42-07, R-WIN42-06, R-LIC-13, R-VIS10-21, R-E2ED-03, R-V645R-04 |
| `hds.gui.system_tab` | 62 | The System tab of the Workbench: the block diagram of the project, where the systems engineer draws it and the AIT engineer and the harness designer build from it, in one view. | The block diagram and the harnesses of the project folder | The System tab: the block diagram as the canvas of the harness work | `hds.blocks`, `hds.gui.a11y`, `hds.gui.block_editor`, `hds.gui.block_editor_base`, `hds.gui.gc_quiet`, `hds.gui.icons`, `hds.gui.strings`, `hds.gui.theme`, `hds.newer_files`, `hds.vocabulary` | R-BLK-64, R-BLK-65, R-BLK-66, R-BLK-67, R-BLK-69, R-BLK-71, R-BLK-72, R-REN-09, R-PERF-07, R-HF-76, R-HF-58, R-A11Y-40, R-HFF-33, R-NET-07, R-CHKF-13, R-PERF-71, R-CHKI-02, R-UPG-11, R-VIS10-11, R-PERF-152, R-PERF-156, R-VAL3-11 |
| `hds.gui.text_view` | 62 | The read-only text field of a text window (About, Getting started; `TextDialog`), whose lines a screen reader reads with the arrows (A11Y4-09), and how it shows its text to NVDA and Orca (WIN42-05, W422-02, W422-03). | A text (About, Getting started), the font and width of the field | The read-only text field of a text window, with its lines as screen readers need them | — | R-WIN42-05, R-W422-02, R-W422-03 |
| `hds.gui.theme` | 62 | The look of the Workbench (the design of HDS 5.3): tokens, palette, style sheet, widget style, bundled fonts and the manager that follows the light or dark scheme of the system. | The colour scheme of the system | The look of the Workbench | `hds.gui.theme.manager`, `hds.gui.theme.palette`, `hds.gui.theme.qss` | — |
| `hds.gui.theme.fonts` | 62 | The bundled fonts: Inter for the interface and JetBrains Mono for IDs, pin numbers and paths. | The bundled fonts (package data) | The font families | `hds.gui.theme.tokens` | — |
| `hds.gui.theme.manager` | 62 | The theme manager: light or dark (following the system), the fonts and the units. | The colour scheme of the system | The applied theme | `hds.gui.theme.fonts`, `hds.gui.theme.palette`, `hds.gui.theme.qss`, `hds.gui.theme.style`, `hds.gui.theme.tokens` | R-POL-02, R-A11Y-21, R-PREF-03 |
| `hds.gui.theme.palette` | 62 | The token-to-palette table and the `QPalette` built from it. | The tokens | `QPalette` | — | R-A11Y-17 |
| `hds.gui.theme.qss` | 62 | The application style sheet, generated from the tokens. | The tokens | The style sheet | `hds.gui`, `hds.gui.theme.palette`, `hds.gui.theme.tokens` | R-VIS-01, R-VIS-13, R-VISB-12, R-A11Y-02, R-VISG-42, R-VISG-48, R-VISF-32, R-VISE-11, R-VISF-09, R-VISG-65, R-VIS10-10, R-VIS10-25 |
| `hds.gui.theme.style` | 62 | The widget style: Fusion, with check boxes and radio buttons drawn from the palette, and the gaps of layouts on the 4 px grid of the tokens. | The palette | The widget style | `hds.gui.a11y`, `hds.gui.menu_search`, `hds.gui.theme.tokens`, `hds.gui.wheel_guard` | R-VIS-02, R-POL-01, R-A11Y-01, R-A11Y-13, R-A11Y-32, R-HFF-37, R-HFF-84, R-A11Y-111, R-A11Y-112, R-WHEEL-01, R-WHEEL-03, R-V645V-01 |
| `hds.gui.theme.tokens` | 62 | Design tokens: the one source of every colour, type size, gap and radius of the Workbench. | — | Colours, type sizes, gaps and radii | — | R-GUI-12, R-FACE-05, R-OVW-03, R-POL-01, R-POL-02, R-A11Y-04, R-VISF-03 |
| `hds.gui.theme.vision` | 62 | How far apart two colours look, for normal sight and in simulated colour blindness. | Two colours | Their distance in simulated colour blindness | `hds.gui.theme.tokens` | R-A11Y-18 |
| `hds.gui.tool_import_gui` | 62 | File > Import of the Workbench: the harness files and the part templates of the tool format (`hds.tool_import`; the format is in its module text). | A harness file, templates and library folders of the tool format | File > Import: a new unsaved harness, library entries, the notes | `hds.adapter`, `hds.config`, `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.file_commands`, `hds.gui.recent`, `hds.gui.strings`, `hds.library`, `hds.meta`, `hds.tool_import`, `hds.yaml_writer` | R-GUI-54, R-GUI-55, R-GUI-90, R-AIT-02, R-AIT-05, R-AIT-06, R-AIT-07, R-AIT-12, R-AIT-13, R-AIT-14, R-HF-14, R-HF-16, R-AIT-25, R-AIT-26, R-AIT-27 |
| `hds.gui.types_dialog` | 62 | Types of the project (Diagram > Types of the project… on the System tab, Design > Types of the project… of the Workbench): the block types, models, interface types, harness kinds, pin terminations and pigtail colour codes of a project (a code: its colours by pin, pin 1 first, and its source; roadmap R94). | `config/types.json` and the files of a project that use its names | The Types window: added, changed, renamed and removed types, carried through the files | `hds.block_icons`, `hds.gui.a11y`, `hds.gui.block_fields`, `hds.gui.dialogs`, `hds.gui.harness_fields`, `hds.gui.icons`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.theme.vision`, `hds.proposal`, `hds.types_edit`, `hds.vocabulary` | R-USE-20, R-PLAN-59, R-DRC-33, R-TYP-06, R-TYP-09, R-VIS-04, R-TYP-12, R-EXC-05, R-TPLFIX-57, R-FLD-11, R-LINE-08, R-FLD-37, R-VISC-09, R-VISC-10, R-BOXC-11, R-PIG-09, R-A11Y-18, R-VISG-40, R-VISG-43, R-VISF-19, R-HF-86, R-HFF-11, R-HFF-10, R-HFF-29, R-VISH-31, R-VISH-32, R-VISG-93, R-DOCF-25, R-A11Y-52, R-A11Y-60, R-PROP-18, R-PROP-21, R-PROP-25, R-HF-112, R-A11Y-128, R-VISF-61, R-VIS10-10, R-REC-18, R-V645R-02 |
| `hds.gui.untitled` | 62 | The autosave copy of a harness that has no file name yet (AUD-34, decision D16). | The document of a harness without a file name | Its autosave copy in the settings folder; the kept copies the start card offers | `hds.files`, `hds.gui.recent`, `hds.yaml_writer` | R-GUI-82, R-V645F4-05 |
| `hds.gui.wheel_guard` | 62 | The mouse wheel scrolls the window and never changes a value (AIT-01, HF10-01, HF6-09). | A mouse wheel event over a drop-down, number field or slider | The event handed to the panel under it (it scrolls); the value unchanged | — | R-WHEEL-01, R-WHEEL-02, R-WHEEL-03 |
| `hds.gui.window_actions` | 62 | The actions of the main window and where they show: the action table (text, key, icon), the menus, the toolbar and how it fits its width, View > a tab, and the state of Undo and Redo (a layer of `hds.gui.main_window.MainWindow`, see `hds.gui.window_base`). | The commands of the window layers | The actions, the menus, the toolbar and its fit to the width | `hds.gui.a11y`, `hds.gui.dialog_commands`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.manual_window`, `hds.gui.preferences_dialog`, `hds.gui.preview_pane`, `hds.gui.start_card`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.tool_import_gui`, `hds.gui.window_base` | R-ARCH-06, R-TPLFIX-90, R-UX-60, R-UX-61, R-UX-62, R-UX-63, R-UX-64, R-UX-65, R-CHG-09, R-HF-69, R-HELP-01, R-HELP-04, R-PEXP-06, R-HKEY-03, R-HKEY-05, R-HKEY-06, R-HKEY-08, R-HFF-38, R-HFF-30, R-DOCF-20, R-GAPF-24, R-PRJDIFF-08, R-SIGREN-07, R-VIS10-16, R-REC-20, R-PREF-01 |
| `hds.gui.window_base` | 62 | The state of the main window of the Workbench and what every part of it needs. | The document | The state of the window; messages, errors, the Show box, the registry of its windows | `hds.connection_list`, `hds.device_pins`, `hds.files`, `hds.gui.a11y`, `hds.gui.block_editor`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.fill_count`, `hds.gui.go_to`, `hds.gui.go_to_warm`, `hds.gui.graphviz_check`, `hds.gui.harness_canvas`, `hds.gui.inspector`, `hds.gui.lookup`, `hds.gui.overview_view`, `hds.gui.pin_matrix_tab`, `hds.gui.preview_pane`, `hds.gui.recent`, `hds.gui.start_card`, `hds.gui.status_fields`, `hds.gui.strings`, `hds.gui.system_tab`, `hds.gui.theme`, `hds.gui.untitled`, `hds.gui.wires_table`, `hds.vocabulary` | R-ARCH-06, R-A11Y-03, R-A11Y-12, R-VISE-23, R-HFF-38, R-A11Y-53, R-GAPF-24, R-WALK-08, R-A11Y-114, R-PERF-90, R-VIS10-16 |
| `hds.gui.window_header` | 62 | The one header of a window of the Workbench (visual audit 10, VIS10-04, decision D2). | The title, one sentence and the rest of the notes of a window; the version | The header of a window with How this works (F1); the head of About | `hds.gui.a11y`, `hds.gui.appicon`, `hds.gui.dialogs`, `hds.gui.icons`, `hds.gui.manual_window`, `hds.gui.strings`, `hds.gui.theme`, `hds.gui.theme.manager` | R-VIS10-20, R-VIS10-21, R-VIS10-22, R-VIS10-23, R-VIS10-24, R-VIS10-26 |
| `hds.gui.wires_table` | 62 | The Wires tab: one row per wire, the columns of `hds.wires_io.COLUMNS`. | The document, pasted rows | The Wires tab; edits; copied rows | `hds.adapter`, `hds.clipboard`, `hds.config`, `hds.drc`, `hds.gui.a11y`, `hds.gui.cell_table`, `hds.gui.commands`, `hds.gui.dialogs`, `hds.gui.empty_cables`, `hds.gui.strings`, `hds.gui.theme`, `hds.pigtail`, `hds.vocabulary`, `hds.wires_io`, `hds.yaml_writer` | R-TPLFIX-95, R-CFG-03, R-PERF-02, R-GUI-41, R-GUI-47, R-GUI-70, R-GUI-72, R-GUI-74, R-GUI-75, R-GUI-86, R-VIS-06, R-UX-20, R-UX-21, R-UX-22, R-UX-23, R-UX-40, R-UX-41, R-UX-44, R-HF-08, R-PIG-09, R-A11Y-01, R-DOCF-09, R-DOCF-27, R-WALK-15, R-PERF-86, R-HF-104, R-CHKK-01, R-CHKK-02, R-CHKK-03, R-E2EC-07, R-REC-11 |
| `hds.gui.yaml_words_note` | 62 | The note that the Workbench shows when it opens a harness whose files write words without quotes that YAML reads as something else (roadmap R167, `hds.yaml_words`): the words with their line, and *Quote them* or *Not now*. | The words of the open files that YAML reads as something else (`hds.yaml_words`) | The note on open with the words: Quote them or Not now (OK only for a read-only file) | `hds.gui.a11y`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.yaml_words` | R-YAML-08, R-VISF-57, R-HF-115 |
| `hds.harness_pdf` | 57 | The harness drawing as a PDF for the cable maker (roadmap R91): `export --pdf`. | The PNG and the BOM rows of `wireviz.parse()`, the harness (title frame), a paper | The PDF for the cable maker: the picture, the BOM table, a title frame on each page | `hds`, `hds.block_outputs`, `hds.files`, `hds.pdf_fonts`, `hds.print_sheet` | R-TPLFIX-85, R-CHG-06, R-PDF-10, R-PDF-11, R-PDF-12, R-PDF-13, R-PDF-14, R-PDF-15, R-VISF-01, R-VISF-04, R-VISG-20, R-VISG-21, R-VISG-22, R-VISF-05, R-VISF-25, R-HF-91, R-VISG-78, R-VISG-79, R-VISG-80, R-VISG-81, R-VISG-82, R-CREDIT-06, R-CREDIT-07, R-VIS10-41, R-VAL2-02, R-VAL2-03, R-VAL2-11, R-VAL2-04 |
| `hds.harness_sides` | 14 | The near and the far end of a harness: the one statement that the 5.3 harness sheet of the plan (`hds.ods.layout53`), the connection overview (`hds.overview`) and the rule `plan-ends` use. | The connectors, joints and wires of the view; the sidecar `plan_side` of a connector | The near and the far end of the harness, and where the wiring gives no clear split | `hds.meta`, `hds.pin_rows` | R-TPLFIX-01, R-TPLFIX-05, R-TPLFIX-93 |
| `hds.inline` | 18 | The inline connectors between the harnesses of a folder (roadmap R31): which connector of which harness plugs into which, and the pairs that do not match. | The `HarnessView`s of a folder (sidecar `mates_harness`, `mates_connector`) | The matched inline pairs between harnesses and the `inline-pair` findings | `hds.adapter`, `hds.meta`, `hds.pin_rows` | R-PRJ-31 |
| `hds.interface_changes` | 41 | The interface changes of a folder of harnesses since a Git revision (`wires --project DIR --since REV`, R19), for change requests. | A folder of `.yml` files and a Git revision (local `git show`) | Interfaces and box pins added, removed or changed since the revision; text, `.ods` | `hds.adapter`, `hds.connection_list`, `hds.diff`, `hds.files`, `hds.git_show`, `hds.interfaces`, `hds.meta`, `hds.ods`, `hds.pin_rows` | R-PRJ-18, R-PRJ-19, R-PRJ-20, R-PRJ-21, R-PRJ-35, R-CHKG-09, R-PERF-28 |
| `hds.interfaces` | 40 | The interfaces between the devices of a folder of harnesses (`wires --project DIR`, R16). | A folder of `.yml` files and their sidecars (`HarnessView`) | Device-to-device interfaces and the box pins (pin data, ICD, far ends); `.ods`, JSON | `hds.adapter`, `hds.connection_list`, `hds.files`, `hds.free_pins`, `hds.mate_sheet`, `hds.meta`, `hds.ods`, `hds.pin_rows`, `hds.schema` | R-PRJ-05, R-PRJ-06, R-PRJ-07, R-PRJ-08, R-PRJ-09, R-PRJ-10, R-PRJ-11, R-PRJ-12, R-RPT-02, R-PRJ-32, R-TPLFIX-82, R-TPLFIX-83, R-MATE-01, R-MATE-09, R-MATE-16, R-PERF-05, R-HF-50, R-FREE-06, R-FREE-07, R-PERF-70, R-PERF-166 |
| `hds.library` | 24 | The connector library: a folder of pure WireViz files, one entry for each connector in them. | A library folder of WireViz `.yml` entries and their sidecars; a document; a device table (CSV, `.ods`); a KiCad netlist | Library entries; a connector added to a document; a new entry file and sidecar | `hds.library.device_data`, `hds.library.device_import`, `hds.library.reading`, `hds.library.writing` | — |
| `hds.library.device_data` | 24 | The devices of a connector library: added to a harness, read and written with the pin data of their sidecar, made from a harness, and their ports (the connectors added on a block). | A library folder; a document | Device connectors with their pin data; device files and their ports | `hds.adapter`, `hds.files`, `hds.library.reading`, `hds.meta`, `hds.yaml_writer` | R-DOCF-04, R-UPG-03, R-PROP-16, R-E2EB-04 |
| `hds.library.device_import` | 24 | A device of the connector library made from a table (`read_device_table`: CSV or `.ods`) or from the connector parts of a KiCad netlist (`read_kicad_netlist`, `import_kicad`). | A device table (CSV, `.ods`); a KiCad netlist | Device connectors; a new device file and sidecar | `hds.config`, `hds.library.device_data`, `hds.library.reading`, `hds.odf_read`, `hds.pin_rows`, `hds.pin_words`, `hds.sexpr` | R-TPLFIX-42, R-TPLFIX-43, R-WALK-17, R-VAL2-10 |
| `hds.library.reading` | 24 | The entries of a connector library read from its folder (`load_library`), the devices in it, the search, and the drift of a harness connector from its entry (R47). | A library folder of WireViz `.yml` entries and their sidecars; a document | Library entries and devices; search hits; the drift of a connector from its entry | `hds.adapter`, `hds.drc`, `hds.file_names`, `hds.meta`, `hds.yaml_words`, `hds.yaml_writer` | R-BLD-44, R-LIB-80, R-YAML-05, R-PROP-25 |
| `hds.library.writing` | 24 | Library entries added to a harness, saved from a harness into the library, and updated in a harness (connectors and cables). | Library entries; a document | A connector or cable added or updated in a document; a new entry file and sidecar | `hds.config`, `hds.drc`, `hds.files`, `hds.library.reading`, `hds.meta`, `hds.yaml_writer` | R-HFF-59, R-DOCF-27, R-LIB-81, R-LIB-82 |
| `hds.library_users` | 29 | Where the connectors of a library entry are used in a project, and their update in every harness of the project at once (R68). | The library, the harnesses and sidecars of a project folder | Per connector entry the harnesses that use it and their drift state; the update of an entry in every harness (each file with its `.bak`) | `hds.library`, `hds.yaml_writer` | R-LIB-70, R-LIB-71, R-LIB-72, R-LIB-73, R-LIB-74, R-LIB-75, R-HF-65, R-GAPF-19 |
| `hds.link_pins` | 45 | The pins of one link of the block diagram as the harnesses build it (roadmap R202). | The block diagram, the harnesses of its folder checked against it, a link id | Per model, each pair of box pins that the link's harnesses join (signal, line, harness, wire) and the lines no wire carries (Pins of IF-5…): TSV, CSV, `.ods`, JSON | `hds.adapter`, `hds.block_verify`, `hds.blocks`, `hds.connection_list`, `hds.drc`, `hds.files`, `hds.interfaces`, `hds.ods`, `hds.pin_rows` | R-WALK-20, R-LINK-01, R-LINK-02, R-LINK-03, R-LINK-04, R-LINK-05, R-CHKH-05, R-CHKH-07, R-CHKH-08, R-CHKH-09, R-CHKH-10, R-CHKH-11 |
| `hds.manual` | 3 | The user manual inside the program (roadmap R75): the user pages of `docs/` as Markdown files in the package (`hds/help/`, with the pictures they show), their chapters and sections, a search over them and where a link of a page goes. | The Markdown pages of the manual in the package (`hds/help/`, copies of `docs/`) | The chapters, their sections and anchors, search hits, where a link goes | — | R-HELP-01, R-HELP-02, R-HELP-05, R-HELP-06, R-HELP-07, R-HF-86 |
| `hds.mate_sheet` | 34 | The bench sheets of a folder of harnesses (roadmap R52): *Mate* and *Chain test*. | The connection list and the nets of a folder (`ProjectNets`, matched inline pairs) | The sheets Mate (safe-to-mate, Expected `to fill in`) and Chain test (across harnesses) | `hds.adapter`, `hds.blocks`, `hds.config`, `hds.connection_list`, `hds.files`, `hds.library`, `hds.meta`, `hds.odf_read`, `hds.ods`, `hds.pin_rows`, `hds.verify_icd` | R-MATE-01, R-MATE-02, R-MATE-03, R-MATE-04, R-MATE-05, R-MATE-07, R-MATE-08, R-MATE-11, R-MATE-12, R-MATE-13, R-MATE-14, R-MATE-15, R-MATE-16, R-HF-82, R-HF-50, R-HF-51, R-FREE-04, R-CHKI-05 |
| `hds.meta` | 4 | The optional sidecar `<harness>.meta.yaml`: engineering data that WireViz does not hold. | `<harness>.meta.yaml` | `Meta`, and the sidecar as text | `hds.meta.base`, `hds.meta.changes`, `hds.meta.document`, `hds.meta.loading`, `hds.meta.records` | — |
| `hds.meta.base` | 4 | The words of the sidecar `<harness>.meta.yaml` (directions, plan sides, units, terminations, kinds), its error (`MetaError`), the readers of a single value, each strict and with the path of the value in its message (numbers, texts, choices, rows, dates, hashes, library sections, IDs, requirement IDs, own fields, lead lengths), and the JSON schema of each value kind (`field_schema`). | A value of the sidecar | `MetaError`, the words of the sidecar, a checked value, the JSON schema of a value | `hds.newer_files`, `hds.pin_rows`, `hds.pin_words`, `hds.vocabulary` | R-YAML-02, R-PROP-15 |
| `hds.meta.changes` | 4 | The two lists of the sidecar: the waivers of a rule (`Waiver`) and the change register of the harness (`Change`, `read_changes`, roadmap R110), with the order of its versions (`version_number`). | The lists `waivers` and `changes` of the sidecar | `Waiver`, `Change` (the change register), the order of its versions | `hds.meta.base`, `hds.newer_files` | — |
| `hds.meta.document` | 4 | The whole sidecar (`Meta`: the records by object, the waivers, the changes, the layout), its top keys, the path of the sidecar of a harness (`meta_path_for`) and its text (`dump_meta`). | The mapping of a whole sidecar; a harness path | `Meta`, the path of its sidecar, the sidecar as text | `hds.meta.base`, `hds.meta.changes`, `hds.meta.records`, `hds.newer_files`, `hds.pin_rows` | — |
| `hds.meta.loading` | 4 | The reading of a sidecar file: the strict YAML loader (`StrictLoader`, `load_yaml`), the text of a file read as UTF-8 (`read_utf8`), the line and column of a key (`locate`, `located`, `yaml_error`), the sidecar of a harness (`load_meta`, `meta_from_text`) and the check of its keys against the harness (`check_keys`). | `<harness>.meta.yaml`, a YAML text, the harness | The strict YAML data, `Meta` of a harness, the line of a key, the keys checked | `hds.meta.base`, `hds.meta.document` | R-UPG-06, R-PERF-39, R-PERF-87, R-E2EC-06, R-PERF-160 |
| `hds.meta.records` | 4 | The records of the sidecar, one per object of the harness: the harness (`HarnessMeta`), a connector (`ConnectorMeta`, with `PART_FIELDS` and `ICD_FIELDS`), a pin (`PinMeta`), a wire (`WireMeta`) and an accessory (`AccessoryMeta`), each read strictly from its mapping. | The mapping of the harness, a connector, a pin, a wire or an accessory | `HarnessMeta`, `ConnectorMeta`, `PinMeta`, `WireMeta`, `AccessoryMeta` | `hds.meta.base`, `hds.newer_files`, `hds.pin_rows` | R-PROP-15 |
| `hds.newer_files` | 0 | The words for a file that a newer Harness Design Studio may have written (UPG-08). | A message about an unknown key, an unknown field or a list in a file that hds reads | The message with the sentence that a newer HDS may have written the file: update HDS, do not change the file (UPG-08) | — | R-UPG-10, R-UPG-16 |
| `hds.odf_read` | 4 | Read the first sheet of an OpenDocument spreadsheet (`.ods`) as rows of text cells. | An `.ods` file (a device table, a wire list, an ICD), read safely | The text rows of its first sheet with their row numbers | — | R-IO-01, R-IO-02, R-IO-03, R-IO-06, R-IO-07, R-IO-09, R-MAT-01, R-TST-02, R-PERF-08, R-HF-25, R-BLIST-01, R-BLIST-04, R-PERF-36, R-VAL2-08 |
| `hds.ods` | 23 | The harness plan (`.ods`) and its independent verifier. | `HarnessView` | The harness plan and its check | `hds.ods.carry`, `hds.ods.layout53`, `hds.ods.odf`, `hds.ods.plan`, `hds.ods.results`, `hds.ods.retest`, `hds.ods.table`, `hds.ods.verify` | — |
| `hds.ods.carry` | 23 | What a plan written again after a change of the change register only carries over from the plan that people filled in (HF7-04, HF8-08). | `HarnessView`, its filled-in plan (`.ods`), the provenance of the last export | The typed cells that the plan written again carries over, and those it does not | `hds`, `hds.adapter`, `hds.odf_read`, `hds.ods.layout53`, `hds.ods.odf`, `hds.ods.plan`, `hds.ods.results`, `hds.provenance` | R-HFF-53, R-LAG-03, R-V645U-01 |
| `hds.ods.fit` | 23 | How many lines a wrapped text cell of an `.ods` sheet takes, and the row height for them. | A text, a column width | The lines of a wrapped cell, the row height | — | R-VISE-09, R-VISF-11, R-VISF-12, R-VISF-13, R-GAPF-21, R-PERF-37 |
| `hds.ods.layout53` | 23 | The sheets of the plan in the layout of HDS 5.3.0 (the layout of the users' template), at the front of the harness plan: *Cover*, *Change_Register*, the harness sheet (named after the harness), *Notes* and one `CON_<device>-<connector>` sheet per box connector. | `HarnessView` | The sheets of the 5.3 layout of the plan | `hds.ods.layout53.base`, `hds.ods.layout53.connector_sheets`, `hds.ods.layout53.cover_notes`, `hds.ods.layout53.sheet_frame` | — |
| `hds.ods.layout53.base` | 23 | The words, columns, styles and the legend of the sheets of the 5.3 layout, and the helpers they share: the cell values, the moved formulas, the print scales, the revisions and the sheet names. | `HarnessView` | The words, columns, styles, legend of the 5.3 sheets; moved formulas, scales, revisions | `hds.adapter`, `hds.ods.fit`, `hds.ods.odf`, `hds.ods.plan`, `hds.pin_rows` | R-VISG-10, R-VISG-11, R-HFF-26, R-VISG-85, R-GAPF-21, R-VIS10-40 |
| `hds.ods.layout53.connector_sheets` | 23 | The box connectors and the two ends of the harness, one `CON_<device>-<connector>` sheet per box connector, and the connector data that the harness sheet lists (lengths, shielding, parts, item numbers). | `HarnessView` | The box connectors, the two ends, the `CON_` sheets and the connector data | `hds.adapter`, `hds.harness_sides`, `hds.meta`, `hds.ods.fit`, `hds.ods.layout53.base`, `hds.ods.odf`, `hds.ods.plan`, `hds.pin_rows` | — |
| `hds.ods.layout53.cover_notes` | 23 | The sheets *Cover*, *Change_Register* and *Notes* (the legend, the team notes and the pigtail table), and all front sheets in their order (`front_sheets`). | `HarnessView` | The sheets Cover, Change_Register and Notes, and all front sheets in order | `hds`, `hds.adapter`, `hds.config`, `hds.meta`, `hds.ods.fit`, `hds.ods.layout53.base`, `hds.ods.layout53.connector_sheets`, `hds.ods.layout53.harness_sheet`, `hds.ods.odf`, `hds.ods.plan`, `hds.pigtail`, `hds.pin_rows`, `hds.provenance`, `hds.vocabulary` | R-VISG-10, R-VISG-12, R-PERF-25, R-PERF-85 |
| `hds.ods.layout53.harness_sheet` | 23 | The harness sheet (named after the harness): a row per near pin with the wire it takes and the far end, the connector blocks and the whole sheet (`_HarnessSheet.build`), on the frame of `hds.ods.layout53.sheet_frame`. | `HarnessView` | The harness sheet: its pin rows and blocks | `hds.adapter`, `hds.ods.layout53.base`, `hds.ods.layout53.connector_sheets`, `hds.ods.layout53.sheet_frame`, `hds.ods.odf`, `hds.ods.plan`, `hds.pigtail`, `hds.pin_rows` | R-VISG-11, R-PERF-25, R-PERF-85, R-VIS10-40 |
| `hds.ods.layout53.sheet_frame` | 23 | The frame of the harness sheet: its state, the title, the column widths, the wrapped cells, the lead table, the part tables, the sums and the reference lines (`_HarnessFrame`). | `HarnessView` | The frame of the harness sheet: title, widths, lead and part tables, sums, reference | `hds.adapter`, `hds.config`, `hds.ods.fit`, `hds.ods.layout53.base`, `hds.ods.layout53.connector_sheets`, `hds.ods.odf`, `hds.ods.plan`, `hds.pigtail`, `hds.pin_rows` | — |
| `hds.ods.odf` | 23 | A small writer of OpenDocument spreadsheets (`.ods`, ODF 1.3), standard library only. | Sheets of cells | An `.ods` file | `hds` | R-PLAN-06, R-PERF-01, R-PLAN-25, R-VISE-09, R-VISF-02, R-VISG-86, R-VISG-87, R-VISH-60, R-LAG-01, R-PERF-163, R-PERF-164 |
| `hds.ods.plan` | 23 | The harness plan: one `.ods` per harness, from the WireViz harness, the sidecar and the config. | `HarnessView`, its `DrcReport` | The harness plan (`.ods`) | `hds.ods.plan.base`, `hds.ods.plan.labels_list`, `hds.ods.plan.net_sheets`, `hds.ods.plan.part_sheets`, `hds.ods.plan.wire_rows`, `hds.ods.plan.workbook` | — |
| `hds.ods.plan.base` | 23 | The words, sheets, columns and styles of the harness plan, and the helpers that every sheet uses: the cells, the leads of a pigtail, the open ends, the row heights and the page breaks. | `HarnessView` | The words, columns and styles of the plan; cells, leads, open ends, row heights, breaks | `hds.adapter`, `hds.budget`, `hds.colours`, `hds.ods.fit`, `hds.ods.odf`, `hds.pigtail`, `hds.pin_matrix`, `hds.pin_rows`, `hds.reqs` | R-GAPF-20, R-GAPF-21, R-PERF-25, R-VIS10-40 |
| `hds.ods.plan.labels_list` | 23 | The label list for a label printer (roadmap R142): `<stem>.labels.csv`, one row per label to print, for the software of a label printer that imports a list, so that nobody types the labels again from the sheet *Labels* of the plan (a `J2` for a `J12` puts a wrong label on a connector). | `HarnessView` | The label list for a label printer (`.labels.csv`) from the rows of Labels | `hds.adapter`, `hds.files`, `hds.ods.plan.base`, `hds.ods.plan.part_sheets` | R-CLBL-10, R-CLBL-11, R-CLBL-13, R-CLBL-17, R-CLBL-21 |
| `hds.ods.plan.net_sheets` | 23 | The nets of the harness and the rows of the sheets Test, Requirements and Workmanship. | `HarnessView` | The nets; the rows of Test, Requirements and Workmanship | `hds.adapter`, `hds.drc`, `hds.ods.odf`, `hds.ods.plan.base`, `hds.pin_rows`, `hds.reqs`, `hds.workmanship` | R-HFF-24 |
| `hds.ods.plan.part_sheets` | 23 | The rows of the sheets Pin matrix, BOM, Budget, Pinout and Labels. | `HarnessView` | The rows of Pin matrix, BOM, Budget, Pinout and Labels | `hds.adapter`, `hds.budget`, `hds.ods.odf`, `hds.ods.plan.base`, `hds.ods.plan.wire_rows`, `hds.pin_matrix`, `hds.pin_rows`, `hds.vocabulary`, `wireviz.wv_bom` | R-CLBL-11, R-CLBL-17, R-GAPF-20 |
| `hds.ods.plan.wire_rows` | 23 | The label and the heading of a connector, and the rows of the sheets Production and Cut list: a row per wire end, the lengths in mm and the cut length from rear to rear. | `HarnessView` | The connector label and heading; the rows of Production and Cut list | `hds.adapter`, `hds.config`, `hds.meta`, `hds.ods.odf`, `hds.ods.plan.base`, `hds.pin_matrix`, `hds.pin_rows` | R-GAPF-20, R-KIND48-03 |
| `hds.ods.plan.workbook` | 23 | The sheets Review, Start here and Provenance, and the whole plan: `plan_workbook`, `plan_bytes` and `write_plan`. | `HarnessView`, its `DrcReport` | Review, Start here, Provenance and the whole plan (`.ods`) | `hds.adapter`, `hds.drc`, `hds.family_gaps`, `hds.files`, `hds.ods.layout53`, `hds.ods.odf`, `hds.ods.plan.base`, `hds.ods.plan.net_sheets`, `hds.ods.plan.part_sheets`, `hds.ods.plan.wire_rows`, `hds.pin_rows`, `hds.provenance` | R-HFF-23, R-HFF-25, R-HFF-53, R-DOCF-41, R-FILL-01, R-PERF-25, R-PERF-85, R-LAG-01, R-LAG-02, R-LAG-04, R-HF-102, R-VAL1-04 |
| `hds.ods.results` | 23 | How far testing got: the written *Result* cells of the *Test* sheet of a filled-in plan (roadmap R49), and the copy of a filled-in plan that a replace keeps (HF3-01, HF3-04). | `HarnessView`, its filled-in plan (`.ods`, sheet *Test*) | The written test results (`12 of 40 written`) or why they are not counted | `hds.adapter`, `hds.config`, `hds.odf_read`, `hds.ods.carry`, `hds.ods.layout53`, `hds.ods.plan`, `hds.ods.retest`, `hds.provenance` | R-TST-01, R-TST-02, R-TST-03, R-TST-04, R-TST-05, R-TST-08, R-TST-09, R-PERF-04, R-HF-20, R-HF-21, R-HF-22, R-HF-23, R-HF-24, R-HF-25, R-HF-75, R-TRACE-13, R-HFF-24, R-HFF-53, R-HFF-54, R-RETEST-06, R-CHKG-03, R-VISF-40, R-PERF-51, R-LAG-04, R-VIS10-18, R-V645U-01 |
| `hds.ods.retest` | 23 | Which tests to repeat after a change (roadmap R168): the test rows of a filled-in plan against the tests of the harness now. | `HarnessView`, its filled-in plan (`.ods`, sheet *Test*); a project folder | The new, changed, gone and unchanged tests; the retest list (`.ods`); per harness | `hds.adapter`, `hds.files`, `hds.odf_read`, `hds.ods.layout53`, `hds.ods.odf`, `hds.ods.plan`, `hds.ods.results`, `hds.ods.table`, `hds.pin_rows` | R-RETEST-01, R-RETEST-02, R-RETEST-03, R-RETEST-04, R-RETEST-09, R-RETEST-10, R-RETEST-12, R-RETEST-13, R-RETEST-16, R-CHKF-06, R-PERF-16, R-CHKG-03, R-CHKG-06, R-CHKG-07, R-VISF-50, R-VISF-52, R-PERF-34, R-PERF-35, R-LAG-04 |
| `hds.ods.table` | 23 | One plain table as an `.ods` sheet: a bold heading row, repeated at the top of each printed page and kept in view when the sheet scrolls, then one row of text cells for each row of the table. | A heading and rows of text | One `.ods` sheet of the table | `hds.ods.fit`, `hds.ods.odf`, `hds.ods.plan`, `hds.pin_rows` | R-PRJ-03, R-PRJ-09, R-PRJ-16, R-PRJ-20, R-VISE-09, R-VISG-84, R-VISG-86, R-VISG-87, R-VISH-60, R-VISH-61, R-NET-10, R-VISF-55 |
| `hds.ods.verify` | 23 | The independent check of a harness plan (`.ods`) against the harness it was written from. | An `.ods` file, `HarnessView`, its `DrcReport` | The list of differences | `hds.ods.verify.base`, `hds.ods.verify.checking` | — |
| `hds.ods.verify.base` | 23 | The words, sheets and columns of the harness plan stated a second time, and the helpers that work out a wire, its ends and its lengths again from the view. | `HarnessView` | The words, sheets and columns of the plan; a wire, its ends and lengths worked out again | `hds.adapter`, `hds.colours`, `hds.ods.verify53` | R-VAL1-11 |
| `hds.ods.verify.checking` | 23 | The plan compared with what it must hold: cells, search, colours, print pages, coverage and the front sheets (`verify_plan`). | An `.ods` file, `HarnessView`, its `DrcReport` | The list of differences | `hds`, `hds.adapter`, `hds.ods.verify.base`, `hds.ods.verify.other_sheets`, `hds.ods.verify.reading`, `hds.ods.verify53`, `wireviz` | R-VISF-30, R-HFF-53, R-VIS10-40 |
| `hds.ods.verify.other_sheets` | 23 | The rows that the sheets Test, Start here, Requirements, Workmanship and the provenance must hold, worked out again from the view. | `HarnessView`, its `DrcReport` | The rows of Test, Start here, Requirements, Workmanship and the provenance | `hds`, `hds.adapter`, `hds.config`, `hds.drc`, `hds.ods.verify.base`, `hds.ods.verify.wire_sheets`, `hds.ods.verify53`, `hds.reqs`, `wireviz` | R-HFF-23, R-HFF-24, R-HFF-25, R-LAG-01, R-VAL1-04, R-KIND48-03 |
| `hds.ods.verify.reading` | 23 | What the plan must hold (`_expected`) and the plan file read again: the zip package, the manifest and the tables of its XML (parsed with `defusedxml`). | An `.ods` file, `HarnessView` | What the plan must hold; its package, manifest and tables read again | `hds.adapter`, `hds.drc`, `hds.ods.verify.base`, `hds.ods.verify.other_sheets`, `hds.ods.verify.wire_sheets`, `hds.ods.verify53` | R-GAPF-20 |
| `hds.ods.verify.wire_sheets` | 23 | The rows that the sheets Production, Pin matrix, Cut list, BOM, Budget, Pinout and Labels must hold, worked out again from the view. | `HarnessView` | The rows of Production, Pin matrix, Cut list, BOM, Budget, Pinout and Labels | `hds.adapter`, `hds.ods.verify.base`, `hds.ods.verify53`, `hds.vocabulary`, `wireviz.wv_bom` | R-E2EC-01, R-VAL1-11 |
| `hds.ods.verify53` | 23 | What the sheets of the 5.3 layout of a harness plan must hold, worked out again from the view. | `HarnessView` | What the sheets of the 5.3 layout must hold | `hds.ods.verify53.base`, `hds.ods.verify53.cover_notes`, `hds.ods.verify53.ends_and_labels` | — |
| `hds.ods.verify53.base` | 23 | The words, places and legend of the sheets of the 5.3 layout stated a second time, the helpers for cells and formulas, and what a sheet must hold (`Expect`). | `HarnessView` | The words, places and legend of the 5.3 sheets stated again; `Expect` | `hds.adapter`, `hds.colours` | R-HFF-26, R-VIS10-40 |
| `hds.ods.verify53.cover_notes` | 23 | What the sheets *Cover*, *Change_Register* and *Notes* must hold, and all front sheets in their order (`front_expected`). | `HarnessView` | What Cover, Change_Register and Notes must hold, and all front sheets in order | `hds.adapter`, `hds.colours`, `hds.ods.verify53.base`, `hds.ods.verify53.ends_and_labels`, `hds.ods.verify53.harness_rows` | R-VISG-10, R-VISG-12 |
| `hds.ods.verify53.ends_and_labels` | 23 | The `CON_` sheets, the groups of wires joined at splices, the two ends of the harness and the label of a connector (`label_of`), worked out again from the view. | `HarnessView` | The `CON_` sheets, joined wires, two ends and connector label worked out again | `hds.adapter`, `hds.meta`, `hds.ods.verify53.base` | — |
| `hds.ods.verify53.harness_rows` | 23 | What the harness sheet must hold: a row per near pin with the wire it takes, the far end, the sums and the parts, worked out again from the view. | `HarnessView` | What the harness sheet must hold | `hds.adapter`, `hds.ods.verify53.base`, `hds.ods.verify53.ends_and_labels` | R-VISG-11 |
| `hds.open_values` | 36 | The values still to fill in of a project: one list for the folder of its harnesses (`harness-design-studio drc --project DIR --to-fill-in`, the sheet *To fill in* of the project report, the count in the head of the System tab; roadmap R157). | A folder of `.yml` files, their sidecars, the config folder | The plan cells that read `to fill in` and the rules not checked for a missing value, per harness, with where each is filled in: text, JSON, `.ods`, CSV | `hds.adapter`, `hds.connection_list`, `hds.drc`, `hds.files`, `hds.mate_sheet`, `hds.ods`, `hds.pin_rows` | R-FILL-01, R-FILL-02, R-FILL-03, R-FILL-04, R-FILL-05, R-FILL-06, R-GAPF-07, R-GAPF-08, R-GAPF-09, R-PERF-14, R-PERF-22, R-PERF-26, R-VISF-53, R-PERF-85, R-HF-102, R-PERF-132 |
| `hds.overview` | 26 | The connection overview of one harness (roadmap R102): the second exception of CLAUDE.md rule 1. | `HarnessView` | The connection overview: one node per connector and joint, the wires grouped by signal (`7 x VBUS`), the places of boxes, joints, lines and labels | `hds.adapter`, `hds.block_outputs`, `hds.harness_sides`, `hds.ods`, `hds.pin_face`, `hds.pin_rows` | R-OVW-01, R-OVW-02, R-OVW-03, R-OVW-04, R-OVW-05, R-VISG-35, R-TPLFIX-01, R-TPLFIX-06, R-TPLFIX-07, R-TPLFIX-08, R-TPLFIX-10, R-VISF-07, R-VISF-08, R-VISF-24, R-VISF-28, R-A11Y-04, R-VISH-50, R-VISH-51, R-VISH-52, R-VISG-90, R-VISG-51, R-VISG-53, R-HFF-90 |
| `hds.overview_pdf` | 58 | The connection overview of a harness as a PDF (roadmap R102, the second exception of CLAUDE.md rule 1): `export --overview-pdf` and File > Export… with the tick "Connection overview (PDF)" write `<harness>.overview.pdf` next to the plan. | `HarnessView`s | The connection overview as a PDF (one A3 page per harness, with the pin faces) | `hds.adapter`, `hds.block_outputs`, `hds.files`, `hds.git_show`, `hds.harness_pdf`, `hds.overview`, `hds.print_sheet` | R-OVW-01, R-OVW-03, R-OVW-06, R-VISG-33, R-VISG-34, R-TPLFIX-06, R-TPLFIX-08, R-VISF-06, R-VISF-07, R-A11Y-04, R-VISH-50, R-VISG-90, R-VISG-92, R-VISG-52, R-VISG-53, R-HFF-90, R-HFF-91, R-CREDIT-07, R-VIS10-41 |
| `hds.part_replace` | 49 | Replace a part number in every harness of a project (roadmap R99, the BOM step): a generic part of the materials list (R98) by the actual part, once the buy has chosen it. | A folder of `.yml` files and sidecars, `config/parts.json`, a part number and its replacement | The changes per harness; each changed harness written once with its `.bak` | `hds.adapter`, `hds.config`, `hds.drc.parts`, `hds.files`, `hds.library_users`, `hds.meta`, `hds.project_parts`, `hds.yaml_writer` | R-BOMR-06, R-BOMR-07, R-BOMR-08, R-TPLFIX-40, R-VISF-22, R-HFF-05, R-HFF-27, R-HFF-71 |
| `hds.part_uses` | 38 | Where a part is used in the whole project (roadmap R182). | A folder of `.yml` files (`HarnessView`, WireViz's BOM rows) and their sidecars | Every item that holds a part, with its harness and the part numbers it is found by; TSV, JSON | `hds.adapter`, `hds.give_way`, `hds.pin_rows` | R-PARTUSE-01, R-PARTUSE-02, R-PARTUSE-03, R-PARTUSE-04, R-PERF-19, R-CHKG-11, R-CHKG-12, R-PERF-172 |
| `hds.pdf_fonts` | 4 | The fonts of the text of the PDFs that Harness Design Studio writes, embedded in each PDF (VAL2-04): Inter Regular (/F1) and Inter SemiBold (/F2), the fonts that the package ships (`src/hds/fonts/`, SIL Open Font License 1.1) and that the pictures already draw with. | A text and a font size; the texts that the pages of a PDF show | Its width in Inter or Inter SemiBold; the text as a PDF string; the embedded subset fonts of the PDF (font, descriptor, font file, ToUnicode, CIDToGIDMap) | `hds.truetype` | R-VAL2-04 |
| `hds.pigtail` | 13 | Pigtail colour codes by pin (roadmap R94). | The sidecar `pigtail` of a connector, the `colour_codes` of `config/types.json` | The colour of a wire on a pigtail pin; the wires of a connector recoloured; the table of a code | `hds.colours`, `hds.meta`, `hds.vocabulary` | R-SJ-10, R-PIG-03, R-PIG-04, R-TPLFIX-62, R-TPLFIX-65 |
| `hds.pin_face` | 4 | Where each pin of a connector sits on a picture of its face: the geometry of the pin face view (roadmap R101; the Inspector draws it, the connection overview of R102 draws it into a PDF). | `RowLayout`, the side (pin face, socket face, wire side) and the insert; pin roles and signals | The place of each pin on the face picture; the colour group of each pin | `hds.pin_rows` | R-FACE-01, R-FACE-02, R-FACE-03, R-FACE-04, R-FACE-05, R-TPLFIX-09, R-TPLFIX-10, R-VISF-03, R-FACE-11 |
| `hds.pin_matrix` | 21 | The Pin matrix of a harness as rows of text: the quick review table of the Workbench. | `HarnessView` | The rows of the Pin matrix as text (the quick review table of the Workbench) | `hds.adapter`, `hds.colours`, `hds.pin_rows` | R-GUI-50, R-PLAN-34, R-PLAN-36, R-CORE-40 |
| `hds.pin_rows` | 3 | The row layout of a connector face: the sidecar field `connectors.<connector>.rows`. | The rows of a connector face, as text | `RowLayout`; the place of two pins on the face | — | R-ROWS-01, R-ROWS-02, R-CORE-40, R-PERF-47, R-FACE-11 |
| `hds.pin_words` | 3 | The words of a team's pin table, read into the fields of HDS (R104 TPL-05, TPL-13). | A direction word or a column heading of a team's pin table; `direction_words` and `pin_columns` of `config/naming.json` | The direction and role of the word, the note that keeps it; the column of the heading | — | R-TPLFIX-41, R-TPLFIX-43, R-TPLFIX-70 |
| `hds.pins` | 4 | Pins as a person types them: a count (`12`), a range (`A1-A8`, `1-8`, `8-1` from high to low) or a list (`1, 2, 3, GND`). | Pins as a person types them | A list of pin names | — | R-CORE-35, R-DOC-03 |
| `hds.print_sheet` | 20 | The sheet of the PDF for print (roadmap R91, R104 TPL-17) without its drawing: the papers, the title frame of a harness, the place of the picture and the height of its smallest text, and the size of the WireViz drawing of a harness. | The harness (title frame, WireViz drawing through `wireviz.parse()`), a paper | The places on the sheet, the smallest text of the drawing on each paper, the warning on text below the team limit | `hds.adapter`, `hds.dot_limit`, `hds.git_show`, `hds.pdf_fonts`, `hds.vocabulary` | R-TPLFIX-85, R-TPLFIX-86, R-CHG-06, R-VISF-01, R-VISG-20, R-VISG-21, R-HF-96, R-VISG-78, R-VISG-79, R-VISG-81, R-DOCF-22, R-CHKH-02, R-CHKH-03, R-CREDIT-07, R-VIS10-41, R-VAL2-02, R-VAL2-05 |
| `hds.project_diff` | 42 | What changed in a project since a Git revision (`diff --project DIR --rev REV`, File > Changes in the project since…, roadmap R181), for a review board, a delivery note to the bench or a change note: "what changed since tag `CDR`?". | A folder of `.yml` files, their sidecars, `system.blocks.yaml` and a Git revision (local `git show`) | Harnesses added, removed, renamed or changed with their diffs, the block diagram changes, the change register rows added; text, JSON, `.ods`, CSV | `hds.adapter`, `hds.block_changes`, `hds.blocks`, `hds.change_register`, `hds.connection_list`, `hds.diff`, `hds.files`, `hds.git_show`, `hds.interface_changes`, `hds.meta`, `hds.ods`, `hds.pin_rows` | R-PRJDIFF-01, R-PRJDIFF-02, R-PRJDIFF-03, R-PRJDIFF-04, R-PRJDIFF-05, R-PRJDIFF-06, R-PRJDIFF-07, R-PERF-17, R-CHKG-08, R-CHKG-09, R-PERF-28, R-PERF-29, R-VISF-55, R-VISF-56 |
| `hds.project_export` | 60 | The export of every harness of a project folder in one step (`export --project DIR`, File > Export project…, roadmap R88). | A folder of `.yml` files, their sidecars, the config folder, the provenance files | Which harnesses need an export and why; each one exported by `hds.export`; one line each | `hds.adapter`, `hds.drc`, `hds.export`, `hds.ods`, `hds.project_status`, `hds.provenance` | R-OVW-07, R-HF-74, R-PEXP-01, R-PEXP-02, R-PEXP-03, R-PEXP-04, R-PEXP-05, R-PEXP-10, R-PDF-16, R-CLBL-15, R-CLBL-18, R-VISF-07, R-VISD-05, R-VISF-01, R-HFF-36, R-VISG-72, R-HFF-53, R-HFF-54, R-HFF-58, R-HFF-63, R-GAPF-22, R-PERF-21, R-DOT-05, R-DOT-12, R-CHKH-04, R-PERF-161, R-PERF-162, R-V645S-04, R-V645S-05, R-V645S-06 |
| `hds.project_parts` | 48 | The parts list of a project: the WireViz BOM rows of all harnesses of a folder, added up per part number (roadmap R99, which takes over R89). | A folder of `.yml` files (`HarnessView`, WireViz's BOM rows), `config/parts.json` | The parts list per part number (qty, unit, harnesses, Generic): `.ods`, CSV, JSON | `hds.adapter`, `hds.config`, `hds.connection_list`, `hds.drc.parts`, `hds.files`, `hds.ods` | R-BOMR-01, R-BOMR-02, R-BOMR-03, R-TPLFIX-47, R-BOMR-04 |
| `hds.project_rename` | 28 | Carry the rename of a block, a connector or a harness through the sidecars of the project (roadmap R43). | A renamed block, connector or harness; the sidecars of its project folder | The sidecars with `mates_device`, `mates_harness` and `mates_connector` changed too | `hds.blocks`, `hds.drc`, `hds.files`, `hds.meta`, `hds.signal_names`, `hds.types_edit` | R-REN-01, R-REN-02, R-REN-03, R-REN-04, R-REN-05, R-REN-06, R-REN-07, R-HF-13, R-HF-04, R-HF-06, R-HF-07, R-PERF-06, R-HF-33, R-GAPF-12, R-PERF-80, R-E2ED-04, R-V645R-03 |
| `hds.project_report` | 55 | The project report of a folder of harnesses: one `.ods` file for a systems engineer, written by *File > Project report…* of the Workbench (roadmap R22). | A folder of `.yml` files, their sidecars, the config folder, `system.blocks.yaml` | The project report: status, interfaces, devices, connections, trace, diagram; `.ods` | `hds.adapter`, `hds.block_boundary`, `hds.block_outputs`, `hds.block_verify`, `hds.blocks`, `hds.connection_list`, `hds.drc`, `hds.files`, `hds.free_pins`, `hds.interfaces`, `hds.mate_sheet`, `hds.odf_read`, `hds.ods`, `hds.open_values`, `hds.project_parts`, `hds.project_status`, `hds.reqs`, `hds.trace` | R-REQ-17, R-RPT-02, R-RPT-03, R-RPT-04, R-BLK-51, R-BOMR-05, R-FLD-07, R-FLD-17, R-TST-11, R-MATE-10, R-MATE-16, R-HF-22, R-FLD-34, R-HF-50, R-HF-51, R-DOC-23, R-TRACE-15, R-FREE-06, R-FILL-07, R-RETEST-15, R-BOUND-05, R-CHKF-15, R-PERF-15, R-PERF-26, R-PERF-27, R-PERF-34, R-PERF-36, R-PERF-132, R-PERF-164 |
| `hds.project_status` | 33 | The status table of the harnesses of a folder (`harness-design-studio drc --project DIR`): which harnesses are ready for a review or a delivery (roadmap R18). | A folder of `.yml` files, their sidecars, the config folder, the provenance files | Per harness: errors, warnings, not checked, blockers, outputs; text, JSON, `.ods`, CSV | `hds.adapter`, `hds.budget`, `hds.drc`, `hds.files`, `hds.inline`, `hds.odf_read`, `hds.ods`, `hds.provenance`, `hds.vocabulary` | R-PRJ-13, R-PRJ-14, R-PRJ-15, R-PRJ-16, R-PRJ-17, R-BLK-22, R-BUD-06, R-RPT-02, R-PRJ-34, R-RED-15, R-TST-01, R-TST-04, R-TST-10, R-PERF-04, R-HF-22, R-HF-25, R-LINE-06, R-FLD-33, R-FLD-34, R-HF-74, R-BOXC-05, R-CLBL-19, R-HFF-26, R-VISG-88, R-VISG-50, R-HFF-54, R-DOCF-42, R-PERF-26, R-PERF-34, R-PERF-132, R-V645S-05 |
| `hds.proposal` | 53 | Propose harnesses… (roadmap R222): which links of the block diagram go together into one harness, for the goals a person picks and puts in order. | The block diagram, the harnesses checked against it, the connector library, the goals in their order and the person's choices | The proposed harnesses (links, kind, plugs, why, notes), the box connectors to choose, the score per goal and what an unmet goal costs; text, JSON, rows for New harnesses… | `hds.block_harness`, `hds.block_verify`, `hds.blocks`, `hds.library`, `hds.proposal.links`, `hds.proposal.project`, `hds.proposal.search` | R-PROP-14, R-PROP-18, R-PROP-21, R-PROP-29, R-PROP-31, R-VAL3-10, R-VAL3-09 |
| `hds.proposal.links` | 53 | The links that Propose harnesses… plans (roadmap R222): each link not built yet with its two ends, the box connector at each end and where HDS knows it from, its kinds, categories and subsystems; the goals a person picks and the settings of one proposal. | The block diagram, the check of its harnesses, the connector library, the settings | The links not built yet with their ends, box connectors, kinds, categories and the questions about box connectors HDS cannot tell | `hds.block_harness`, `hds.block_verify`, `hds.blocks`, `hds.library`, `hds.meta`, `hds.pin_rows` | R-PROP-09, R-PROP-11, R-PROP-13, R-PROP-15, R-PROP-18, R-PROP-25 |
| `hds.proposal.project` | 53 | What a proposal reads from a project folder (roadmap R222): the harnesses against the block diagram, their kinds and the box connectors they take, the connector library and the category pairs of `config/segregation.json`. | A project folder: its harnesses, config folder and library | The facts a proposal reads: the check against the diagram, kinds, box connectors taken, category pairs of segregation.json | `hds.adapter`, `hds.block_harness`, `hds.block_verify`, `hds.blocks`, `hds.config`, `hds.drc`, `hds.files`, `hds.library`, `hds.newer_files`, `hds.proposal.links` | R-PROP-19, R-PROP-21, R-PROP-26, R-UPG-10 |
| `hds.proposal.search` | 53 | The search of Propose harnesses… (roadmap R222): which links go into one harness. | The links of one kind or of every kind, the settings | The grouping of the links into harnesses (a fixed search, the same answer every time) | `hds.proposal.links` | R-PROP-07 |
| `hds.provenance` | 12 | Provenance of the outputs: which tool made them, from which input files. | `HarnessView`, its input files; the outputs of an export | The stamp (versions, input hashes), `<stem>.provenance.json`, the list of stale outputs | `hds`, `hds.adapter`, `hds.config`, `hds.dot_limit`, `hds.files`, `hds.meta`, `hds.newer_files`, `hds.reqs`, `wireviz` | R-OUT-01, R-OUT-02, R-CFG-05, R-CORE-43, R-OUT-05, R-OUT-07, R-OUT-08, R-LIB-34, R-LIB-35, R-PRJ-14, R-REQ-05, R-SIG-05, R-CLBL-12, R-CLBL-19, R-CLBL-23, R-WKM-02, R-HFF-23, R-HFF-24, R-HFF-42, R-UPG-16, R-HF-100, R-V645U-01, R-KIND48-03 |
| `hds.reqs` | 7 | The known requirement IDs of a project: the optional `config/requirements.csv` (roadmap R20). | `config/requirements.csv`: the requirement IDs and titles of the project | `KnownRequirements` | `hds.files`, `hds.meta` | R-REQ-02, R-REQ-30, R-REQ-31, R-DOCF-08 |
| `hds.schema` | 24 | The JSON Schemas (draft 2020-12) of the sidecar, of each config file and of the block diagram `system.blocks.yaml` of a project, for an editor, and of the JSON of the interfaces between the devices of a project (`wires --project DIR --format json`). | The field checks of the sidecar, the keys and checks of the config files, the keys of the block diagram | JSON Schemas of the sidecar, the config files and the block diagram; a VS Code settings fragment | `hds.blocks`, `hds.config`, `hds.drc.parts`, `hds.files`, `hds.meta`, `hds.vocabulary` | R-PLAN-04, R-CFG-02, R-META-01, R-CFG-06, R-CFG-07, R-DRC-24, R-PRJ-10, R-BLK-09, R-BLK-20, R-BUD-01, R-BUD-07, R-REQ-01, R-REQ-14, R-PRJ-30, R-PRJ-32, R-TYP-02, R-BLK-73, R-RED-10, R-MAT-03, R-TPLFIX-50, R-TPLFIX-83, R-FLD-06, R-FOLD-01, R-LINE-01, R-FLD-30, R-CHG-01, R-DOCF-40, R-LIB-79, R-FREE-07, R-GAPF-02, R-PROP-23, R-PROP-26 |
| `hds.sexpr` | 4 | A small reader of S-expressions, the text form of a KiCad netlist. | S-expression text (a KiCad netlist) | A tree of atoms and lists with lines | — | R-LIB-11 |
| `hds.signal_names` | 3 | How two signal names pair: the same line, or the two ends of one line (TX and RX). | Two signal names; the line ends, endings and prefixes of `config/naming.json` | Whether they are the same line or the two ends of one line; a hint for `naming.json` | — | R-TPLFIX-74, R-TPLFIX-76, R-SIG-01, R-SIG-02, R-SIG-03, R-SIG-04, R-HF-18, R-HF-19, R-HF-33, R-LINE-02, R-HF-63, R-VAL1-06 |
| `hds.signal_rename` | 50 | Rename a signal in every harness of a project (roadmap R179). | A folder of `.yml` files and sidecars, `config/` and the library, a signal name and its new name | The places per harness, case twins, clashes and what else names it; every changed harness written as one step with its `.bak` | `hds.adapter`, `hds.config`, `hds.drawn_texts`, `hds.files`, `hds.library`, `hds.library_users`, `hds.meta`, `hds.signal_names`, `hds.vocabulary`, `hds.yaml_words`, `hds.yaml_writer` | R-SIGREN-01, R-SIGREN-02, R-SIGREN-03, R-SIGREN-04, R-SIGREN-05, R-SIGREN-08, R-PERF-18, R-CHKG-01, R-CHKG-04, R-CHKG-05, R-WALK-17, R-PERF-32, R-E2ED-05, R-VAL2-01 |
| `hds.signal_rows` | 37 | Find a signal in the whole project (roadmap R169). | The nets of the harnesses of a folder (`ProjectNets`, matched inline pairs) | Every wire that carries a signal, with its harness, kind and both ends; TSV, JSON | `hds.adapter`, `hds.connection_list`, `hds.give_way`, `hds.pin_rows`, `hds.verify_icd` | R-SIG-06, R-SIG-07, R-SIG-08, R-SIG-09, R-CHKF-08, R-PERF-172, R-PERF-174 |
| `hds.standards` | 25 | Team standards: the config folder of a project, saved under a name, so that a team or a company starts each project from its own settings and keeps them alike. | A config folder, the standards folder of the team | A team standard (the config files and `standard.json`); a config folder from one | `hds`, `hds.block_icons`, `hds.config`, `hds.file_names`, `hds.files`, `hds.newer_files`, `hds.types_edit`, `hds.vocabulary` | R-STD-01, R-STD-02, R-STD-03, R-TYP-14, R-BLD-44, R-GAPF-25, R-PROP-19, R-UPG-10, R-UPG-13, R-E2ED-02 |
| `hds.thread_output` | 9 | What one thread prints, kept apart from what the other threads print (WireViz prints its warnings). | What a thread prints (WireViz prints its warnings) | What it printed inside a block, kept apart from the other threads | — | R-PERF-69 |
| `hds.tool_import` | 56 | Import the harness files and the part templates of a team's own WireViz tool into pure WireViz with the sidecar, and into the connector library. | A harness file and the templates files of the tool format (YAML with pinlevel and pinfunction, parts through anchors) | A pure WireViz document with its sidecar and notes; library entries; copied pictures | `hds.tool_import.batch`, `hds.tool_import.building`, `hds.tool_import.reading`, `hds.tool_import.reimport_merge`, `hds.tool_import.templates` | — |
| `hds.tool_import.batch` | 56 | Many harness files of the tool format at once (`import_tool_files`, R45): the harness files of the given files and folders, each with its own result. | Harness files and folders of the tool format | One output harness per file, with its notes or its problem | `hds.adapter`, `hds.library`, `hds.meta`, `hds.tool_import.building`, `hds.tool_import.reading`, `hds.tool_import.reimport_merge`, `hds.yaml_writer` | — |
| `hds.tool_import.building` | 56 | A harness of the tool format made into pure WireViz with the sidecar (`import_tool_harness`): parts, pins, names, pictures, the company logo and the notes of the import. | The YAML data of a harness of the tool format | A pure WireViz document with its sidecar and notes; copied pictures | `hds.adapter`, `hds.meta`, `hds.tool_import.reading`, `hds.yaml_writer`, `wireviz.wv_helper` | — |
| `hds.tool_import.reading` | 56 | The harness files and templates files of the tool format read as YAML: safe, size-checked, with the anchors of the templates resolved (`find_templates`, `read_tool_templates`). | A harness file and the templates files of the tool format | The YAML data with the templates resolved; the templates found | `hds.meta`, `wireviz.DataClasses` | — |
| `hds.tool_import.reimport_merge` | 56 | An import over a harness that is there (R67): the new pin `level` and `function` merged into the old sidecar (`merge_sidecar`), with the list of the changes (`Reimport`). | The old harness and sidecar; the imported document | The merged sidecar and the list of the changes | `hds.adapter`, `hds.config`, `hds.diff`, `hds.meta`, `hds.pin_rows`, `hds.tool_import.building`, `hds.tool_import.reading`, `hds.yaml_writer` | R-CHG-07, R-DOCF-04 |
| `hds.tool_import.templates` | 56 | The part templates of the tool written into the connector library (`import_tool_templates`). | The templates files of the tool format | Library entry files with their sidecars and pictures | `hds.adapter`, `hds.files`, `hds.library`, `hds.meta`, `hds.tool_import.building`, `hds.tool_import.reading`, `hds.yaml_writer` | — |
| `hds.trace` | 47 | The requirement trace matrix of a project (roadmap R20). | A folder of `.yml` files and their sidecars (`HarnessView`), `config/requirements.csv` | The requirement trace matrix (requirement, title, harness, item): `.ods`, TSV, CSV | `hds.adapter`, `hds.block_verify`, `hds.blocks`, `hds.connection_list`, `hds.drc`, `hds.files`, `hds.ods`, `hds.pin_rows`, `hds.reqs` | R-REQ-06, R-REQ-15, R-REQ-16, R-RPT-03, R-HF-73, R-TRACE-10, R-TRACE-11, R-TRACE-12, R-TRACE-13, R-TRACE-14, R-TRACE-15, R-HF-97, R-HFF-34 |
| `hds.truetype` | 3 | A TrueType font read and cut down to the glyphs that a document uses (a subset), for the fonts that the PDFs of Harness Design Studio embed (`hds.pdf_fonts`, VAL2-04). | A TrueType font file that the package ships (`src/hds/fonts/`) | Its glyphs, widths and metrics; a subset font file with only the glyphs asked for | — | R-VAL2-04 |
| `hds.types_edit` | 24 | Rename, change or remove a block type, model, interface type, harness kind, pin termination or pigtail colour code of a project, and carry the change through every file that uses it. | `config/types.json`, the block diagram, the sidecars and the kind folders of a project | The same files with a type, model, kind or pin termination renamed or removed everywhere | `hds.block_icons`, `hds.blocks`, `hds.config`, `hds.files`, `hds.meta`, `hds.newer_files`, `hds.vocabulary` | R-PLAN-57, R-TYP-04, R-TYP-09, R-TYP-12, R-TYP-13, R-REN-02, R-TPLFIX-51, R-FLD-08, R-HF-38, R-FLD-32, R-BOXC-09, R-PIG-02, R-PIG-08, R-HFF-70, R-HFF-72, R-HFF-73, R-DOCF-07, R-GAPF-13, R-PROP-25, R-UPG-14, R-E2ED-01, R-E2ED-02 |
| `hds.verify_icd` | 32 | Verify a harness against an ICD wire list (`harness-design-studio verify --against`). | `HarnessView`, an ICD wire list (CSV, TSV, XLSX) or a KiCad netlist | The missing, extra, crossed, miswired and duplicated wires and other signal names | `hds.adapter`, `hds.config`, `hds.library`, `hds.wires_io`, `hds.yaml_writer` | R-GUI-92, R-VER-01, R-VER-02, R-VER-03, R-VER-04, R-PRJ-01, R-IO-05 |
| `hds.vocabulary` | 3 | The names a project can extend: block types, models, interface types, harness kinds, pin terminations and pigtail colour codes. | `config/types.json` of a project | `Types`: the shipped and own block types, models, interface types and harness kinds | `hds.vocabulary.base`, `hds.vocabulary.edits`, `hds.vocabulary.reading`, `hds.vocabulary.writing` | — |
| `hds.vocabulary.base` | 3 | The words of `config/types.json` (`TYPES_FILE`, the sections and keys, the patterns of a name), its error (`TypesError`), the entries of its sections (`FieldDef`, `HarnessField`, `BlockType`, `InterfaceType`, `Named`, `Termination`, `ColourCode`), the style of a name that no list has (`fallback_block`, `fallback_interface`), the shipped names, `Types` (what a project uses) and the entries that differ from the shipped ones (`own_entries`). | The shipped names; the types a project uses | The words and entries of `config/types.json`, `TypesError`, `Types`; the own entries | — | R-DRC-27, R-BOXC-07, R-PROP-17, R-REC-18, R-VAL1-05 |
| `hds.vocabulary.edits` | 3 | The edits of the names of a project: each returns new types (`put`, `remove`, `rename`, the colours, lines and own fields of a type, the own fields of the harnesses); `hds.types_edit` carries them through the files. | The types of a project, an added, changed, renamed or removed entry or own field | New types for each edit (`hds.types_edit` carries them through the files) | `hds.file_names`, `hds.vocabulary.base`, `hds.vocabulary.reading` | R-DRC-27, R-BOXC-09, R-PROP-17, R-RECD-03 |
| `hds.vocabulary.reading` | 3 | The reading of `config/types.json`: each value checked as strictly as the other config files (`check_name`, `read_field`, `read_lines`, `read_colours`, `from_dict`), the prefixes of new joints and splices (`check_joint_prefix`, `prefix_case_twin`) and the file of a project (`types_path`, `load_types`). | `config/types.json` of a project, a value of it | `Types` read and checked; a name, a field, lines, colours; the joint and splice prefix | `hds.block_icons`, `hds.colours`, `hds.newer_files`, `hds.vocabulary.base` | R-DRC-27, R-BOXC-08, R-HFF-74, R-PROP-17, R-UPG-10 |
| `hds.vocabulary.writing` | 3 | The writing of `config/types.json`: its text (`dump_types`: the same types always give the same text) and the JSON schema of the file (`types_json_schema`). | The types of a project | The text of `config/types.json` (same types, same text); its JSON schema | `hds.block_icons`, `hds.vocabulary.base` | R-DRC-27, R-BOXC-08, R-PROP-17, R-VAL1-05 |
| `hds.wires_io` | 24 | Wire lists in and out: CSV, TSV (also pasted text), XLSX and ODS in; CSV and TSV out. | CSV, TSV, XLSX or pasted text; a document | Wire rows; a CSV or TSV file | `hds.adapter`, `hds.config`, `hds.drawn_texts`, `hds.meta`, `hds.odf_read`, `hds.pigtail`, `hds.pins`, `hds.vocabulary`, `hds.yaml_writer` | R-ARCH-03, R-CLI-07, R-GUI-20, R-ROWS-03, R-DRC-07, R-CFG-03, R-PERF-02, R-CORE-31, R-CORE-32, R-CORE-33, R-CORE-34, R-CORE-35, R-CORE-36, R-CORE-48, R-VER-04, R-IO-01, R-IO-02, R-IO-03, R-IO-04, R-IO-05, R-IO-06, R-IO-08, R-PIG-04, R-GAPF-26, R-VAL2-01 |
| `hds.workmanship` | 19 | Workmanship references (roadmap R97): which process of a harness follows which reference. | `HarnessView` and `config/workmanship.json` | The processes of a harness with their items, the references, the splices and joints | `hds.adapter`, `hds.config`, `hds.pin_rows` | R-TPLFIX-84, R-SJ-10, R-WKM-09, R-HF-92 |
| `hds.yaml_words` | 5 | Words that YAML reads as something else (roadmap R167). | The text of a harness, a sidecar or a system.blocks.yaml | The words written without quotes that YAML reads as something else, with line, column and fix; the text with them quoted | `hds.meta` | R-YAML-01, R-YAML-02, R-YAML-05, R-CHKF-01, R-CHKF-02, R-CHKF-03, R-CHKF-04, R-CHKF-05, R-VAL1-03 |
| `hds.yaml_writer` | 21 | Edit a harness as a pure WireViz document and write it out, deterministically. | A `.yml` file and its sidecar; edits | Pure WireViz YAML and the sidecar, written deterministically | `hds.yaml_writer.connectors`, `hds.yaml_writer.document`, `hds.yaml_writer.values` | R-REC-12 |
| `hds.yaml_writer.connectors` | 21 | The edits of the connectors of a harness document: add, insert, rename and remove a connector, its pins and signals, splices and solder joints, a wire split at a splice, the accessories of a part and the paste of copied items (a layer of `hds.yaml_writer.HarnessDoc`). | The document, clipboard items | Connector, pin, splice, joint, accessory and paste edits | `hds.adapter`, `hds.meta`, `hds.pins`, `hds.vocabulary`, `hds.yaml_writer.values`, `hds.yaml_writer.wires`, `wireviz.wv_helper` | R-PLAN-56, R-BUD-11, R-TPLFIX-50, R-SJ-01, R-SJ-03, R-SJ-04, R-SJ-05, R-SJ-06, R-SJ-07, R-HFF-59, R-DOCF-04, R-UPG-03, R-HF-104 |
| `hds.yaml_writer.document` | 21 | The document of a harness without its edits: read (`load`, `from_yaml`), write (`save`, `to_yaml`, `to_meta`), check with WireViz (`check`, `parse`) and the views of its connectors, cables and wires. | A `.yml` and its sidecar | The document read, checked and written; its connectors, cables and wires | `hds.adapter`, `hds.drawn_texts`, `hds.files`, `hds.meta`, `hds.yaml_words`, `hds.yaml_writer.values` | R-HF-29, R-CHG-14, R-HFF-59, R-GAPF-11, R-GAPF-16, R-CHKF-04, R-PERF-86, R-PERF-93, R-PERF-87, R-WA-03, R-CHKK-01, R-PERF-165 |
| `hds.yaml_writer.values` | 21 | The values of a harness document: the normal form of WireViz data (`normalise`), the checks of colours, gauges, lengths and names, the YAML writer, the pictures of a document and the errors (`DocError`). | WireViz data, colours, gauges, lengths, names, pictures | The normal form, the checks of the values, the YAML text, `DocError` | `hds.adapter`, `hds.colours`, `hds.files`, `hds.meta`, `hds.thread_output`, `wireviz.DataClasses`, `wireviz.wv_helper` | R-SJ-01, R-HFF-59, R-UPG-01, R-UPG-02, R-PERF-69, R-PERF-93, R-REC-12 |
| `hds.yaml_writer.wires` | 21 | The edits of the wires and cables of a harness document: add, change, move and remove a wire, the cable values, shields, and the grouping of wires into one cable or bundle (a layer of `hds.yaml_writer.HarnessDoc`). | The document | Wire, cable, shield and grouping edits | `hds.meta`, `hds.yaml_writer.document`, `hds.yaml_writer.values` | R-HF-29, R-SIGREN-01, R-REC-10, R-REC-11, R-REC-15, R-VAL2-06 |

## Requirements and components

Each requirement of [the trace](traceability.csv) and the components that its column *code* names: a module of hds, or a folder or file of the repository.

| Requirement | Components |
| --- | --- |
| R-CORE-01 | `hds.adapter`, `src/hds/cli`, `hds.gui.preview_pane` |
| R-CORE-02 | `src/wireviz` |
| R-CORE-03 | `src/hds/yaml_writer` |
| R-CORE-04 | `src/hds/meta`, `src/hds/config` |
| R-CORE-05 | `hds.drc.report`, `src/hds/ods/plan` |
| R-CORE-06 | `src/hds` |
| R-CORE-07 | `hds.gui.main_window` |
| R-CORE-08 | `pyproject.toml`, `tools/build_installer.py` |
| R-CORE-20 | `src/hds/yaml_writer`, `src/hds/meta` |
| R-CORE-21 | `hds.adapter`, `hds.drc.context`, `src/hds/yaml_writer` |
| R-CORE-22 | `src/hds/yaml_writer` |
| R-CORE-23 | `src/hds/yaml_writer` |
| R-CORE-24 | `hds.clipboard`, `src/hds/yaml_writer` |
| R-CORE-25 | `hds.clipboard`, `src/hds/yaml_writer` |
| R-CORE-26 | `src/hds/meta`, `src/hds/yaml_writer` |
| R-CORE-27 | `src/hds/library` |
| R-CORE-30 | `src/hds/yaml_writer`, `src/hds/library`, `src/hds/tool_import`, `src/hds/cli`, `hds.gui.preview_pane`, `hds.gui.dialogs` |
| R-ARCH-01 | `tools/components.py`, `src/hds` |
| R-ARCH-02 | `hds.colours` |
| R-ARCH-03 | `hds.clipboard`, `src/hds/library`, `src/hds/tool_import`, `hds.wires_io`, `hds.drc.electrical` |
| R-ARCH-04 | `hds.gui.dialogs`, `hds.gui.inspector`, `hds.gui.harness_canvas` |
| R-ARCH-05 | `hds.gui.dialogs`, `hds.gui.inspector`, `hds.gui.harness_canvas` |
| R-ARCH-06 | `hds.gui.window_base`, `hds.gui.file_commands`, `hds.gui.project_commands`, `hds.gui.edit_commands`, `hds.gui.dialog_commands`, `hds.gui.window_actions`, `hds.gui.main_window` |
| R-ARCH-07 | `src/hds/yaml_writer` |
| R-ARCH-08 | `hds.gui.main_window`, `src/hds/yaml_writer` |
| R-ARCH-09 | `hds.gui.block_editor_base`, `hds.gui.block_canvas_commands`, `hds.gui.block_harness_commands`, `hds.gui.block_port_commands`, `hds.gui.block_file_commands`, `hds.gui.block_editor_actions`, `hds.gui.block_editor` |
| R-ARCH-10 | `hds.gui.block_properties`, `hds.gui.block_editor_base` |
| R-ARCH-11 | `hds.gui.block_editor` |
| R-ARCH-15 | `src/hds/cli` |
| R-ARCH-16 | `hds.gui.dialogs`, `hds.gui.add_connector_dialog`, `hds.gui.check_dialog`, `hds.gui.icd_dialog`, `hds.gui.export_dialog`, `hds.gui.report_dialog`, `hds.gui.config_dialog` |
| R-ARCH-17 | `src/hds/cli`, `hds.gui.dialogs` |
| R-ARCH-18 | `src/hds/cli`, `hds.cli.__main__` |
| R-ARCH-20 | `src/hds/block_outputs` |
| R-ARCH-21 | `src/hds/library` |
| R-ARCH-22 | `src/hds/tool_import` |
| R-ARCH-23 | `src/hds/block_outputs`, `src/hds/library`, `src/hds/tool_import` |
| R-ARCH-24 | `src/hds/block_outputs`, `src/hds/library`, `src/hds/tool_import` |
| R-ARCH-30 | `src/hds/config` |
| R-ARCH-31 | `src/hds/config` |
| R-ARCH-32 | `src/hds/ods/verify` |
| R-ARCH-33 | `src/hds/ods/verify` |
| R-ARCH-34 | `hds.gui.harness_canvas_base`, `hds.gui.harness_canvas_sync`, `hds.gui.harness_canvas`, `hds.gui.harness_canvas_items` |
| R-ARCH-40 | `src/hds/ods/plan` |
| R-ARCH-41 | `src/hds/ods/layout53` |
| R-ARCH-42 | `src/hds/ods/layout53` |
| R-ARCH-43 | `src/hds/ods/verify53` |
| R-ARCH-44 | `src/hds/ods/plan`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-ARCH-45 | `src/hds/ods/plan`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-ARCH-50 | `src/hds/blocks` |
| R-ARCH-51 | `src/hds/blocks` |
| R-ARCH-52 | `src/hds/blocks` |
| R-ARCH-53 | `src/hds/blocks` |
| R-ARCH-54 | `hds.gui.inspector_base`, `hds.gui.inspector_sections`, `hds.gui.inspector`, `hds.gui.inspector_fields`, `hds.gui.inspector_widgets` |
| R-ARCH-55 | `hds.gui.inspector_base`, `hds.gui.inspector_sections`, `hds.gui.inspector` |
| R-ARCH-56 | `src/hds/vocabulary` |
| R-ARCH-57 | `src/hds/vocabulary` |
| R-ARCH-58 | `src/hds/vocabulary` |
| R-ARCH-59 | `hds.gui.block_canvas_items`, `hds.gui.block_canvas_base`, `hds.gui.block_canvas_view`, `hds.gui.block_canvas` |
| R-ARCH-60 | `hds.gui.block_canvas_base`, `hds.gui.block_canvas_view`, `hds.gui.block_canvas` |
| R-ARCH-61 | `hds.gui.device_window_base`, `hds.gui.new_device_dialog`, `hds.gui.kicad_import_dialog`, `hds.gui.device_window` |
| R-ARCH-62 | `hds.gui.device_window`, `hds.gui.new_device_dialog`, `hds.gui.kicad_import_dialog` |
| R-ARCH-63 | `src/hds/vocabulary`, `hds.gui.block_canvas_items`, `hds.gui.device_window_base` |
| R-ARCH-64 | `src/hds/meta` |
| R-ARCH-65 | `src/hds/meta` |
| R-ARCH-66 | `src/hds/meta` |
| R-ARCH-67 | `src/hds/block_edit` |
| R-ARCH-68 | `src/hds/block_edit` |
| R-ARCH-69 | `src/hds/block_edit` |
| R-ARCH-70 | `src/hds/meta`, `src/hds/block_edit` |
| R-ARCH-71 | `src/hds/meta`, `src/hds/block_edit` |
| R-ARCH-72 | `hds.gui.block_editor_base`, `hds.gui.block_editor_head` |
| R-ARCH-73 | `hds.gui.block_file_commands`, `hds.gui.block_harness_commands`, `hds.gui.block_port_commands`, `hds.gui.block_editor` |
| R-ARCH-74 | `hds.gui.block_editor_base`, `hds.gui.block_editor_head` |
| R-ARCH-75 | `hds.gui.block_editor_head` |
| R-ARCH-76 | `hds.gui.block_editor_head`, `hds.gui.block_editor_base` |
| R-ARCH-77 | `hds.cli.blocks_commands`, `hds.cli.blocks_base`, `hds.cli.blocks_drawing`, `hds.cli.blocks_edits` |
| R-ARCH-78 | `src/hds/cli` |
| R-ARCH-79 | `hds.cli.harness_commands`, `hds.cli.harness_base`, `hds.cli.harness_export` |
| R-ARCH-80 | `hds.gui.block_editor_actions`, `hds.gui.block_canvas_commands` |
| R-ARCH-81 | `hds.gui.block_file_commands`, `hds.gui.block_port_commands` |
| R-ARCH-82 | `hds.gui.block_file_commands`, `hds.gui.block_port_commands`, `src/hds/cli` |
| R-ARCH-83 | `hds.cli.blocks_drawing`, `hds.gui.block_file_commands`, `hds.gui.block_port_commands` |
| R-ARCH-84 | `src/hds/cli`, `hds.gui.block_file_commands`, `hds.gui.block_port_commands` |
| R-CLI-01 | `src/hds/cli` |
| R-CLI-02 | `src/hds/cli`, `hds.drc` |
| R-CLI-03 | `src/hds/cli`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-CLI-04 | `src/hds/cli` |
| R-CLI-05 | `src/hds/config` |
| R-CLI-06 | `hds.drc.parts` |
| R-CLI-07 | `hds.wires_io` |
| R-CLI-08 | `hds.gui.app` |
| R-CLI-09 | `hds.diff`, `hds.git_show`, `src/hds/cli` |
| R-OUT-01 | `hds.provenance`, `src/hds/ods/plan`, `src/hds/ods/verify`, `hds.drc.report` |
| R-OUT-02 | `hds.provenance`, `src/hds/cli`, `hds.gui.dialogs` |
| R-OUT-03 | `tests/fixtures/golden` |
| R-RULE-01 | `hds.drc.rules`, `hds.drc.electrical`, `hds.drc.standard_rules` |
| R-RULE-02 | `hds.drc.report`, `src/hds/meta` |
| R-RULE-03 | `docs/FAMILY_GROUPS.md` |
| R-GUI-01 | `hds.gui.commands` |
| R-GUI-02 | `src/hds/cli`, `hds.gui.main_window` |
| R-GUI-03 | `hds.gui.edit_dialogs`, `hds.gui.lookup`, `hds.gui.commands`, `hds.files` |
| R-GUI-04 | `hds.example_copy`, `src/hds/examples`, `hds.gui.edit_dialogs`, `hds.gui.recent`, `hds.gui.main_window`, `pyproject.toml` |
| R-GUI-05 | `hds.gui.lookup`, `hds.gui.harness_canvas`, `hds.gui.main_window` |
| R-GUI-06 | `src/hds/config`, `hds.gui.dialogs`, `hds.gui.inspector`, `hds.gui.lookup` |
| R-GUI-07 | `hds.gui.lookup`, `hds.gui.edit_dialogs` |
| R-GUI-08 | `src/hds/yaml_writer`, `hds.gui.main_window`, `hds.gui.inspector` |
| R-GUI-09 | `hds.gui.dialogs`, `hds.gui.lookup` |
| R-GUI-10 | `hds.git_author`, `hds.gui.main_window` |
| R-GUI-11 | `.github/workflows/ci.yml` |
| R-GUI-12 | `hds.gui.theme.tokens`, `hds.gui.harness_canvas` |
| R-GUI-13 | `src/hds/gui/theme` |
| R-GUI-14 | `hds.gui.strings` |
| R-GUI-15 | `hds.gui.a11y`, `hds.gui.harness_canvas` |
| R-GUI-16 | `hds.gui.dialogs`, `hds.gui.main_window`, `hds.gui.inspector` |
| R-GUI-17 | `hds.gui.inspector`, `hds.gui.strings` |
| R-GUI-18 | `hds.gui.metadata`, `hds.gui.inspector`, `hds.gui.cell_table` |
| R-GUI-19 | `hds.gui.pin_table`, `hds.gui.cell_table`, `hds.gui.inspector`, `hds.gui.main_window` |
| R-TPLFIX-44 | `hds.gui.pin_table`, `hds.gui.strings` |
| R-TPLFIX-45 | `hds.gui.pin_table`, `hds.gui.file_commands`, `hds.gui.inspector`, `hds.gui.main_window` |
| R-GUI-20 | `hds.wires_io`, `src/hds/yaml_writer`, `hds.gui.edit_dialogs`, `hds.gui.main_window` |
| R-DOC-01 | `docs/CLI.md`, `docs/META_FORMAT.md`, `docs/ECSS_RULES.md` |
| R-EX-01 | `src/hds/examples` |
| R-EX-02 | `docs/EXAMPLES.md` |
| R-EX-03 | `src/hds/examples/project`, `pyproject.toml` |
| R-EX-04 | `src/hds/examples/project/system.blocks.yaml` |
| R-EX-05 | `src/hds/examples/project` |
| R-EX-06 | `hds.example_copy`, `hds.gui.edit_dialogs`, `hds.gui.main_window`, `hds.gui.strings` |
| R-EX-07 | `tools/usability_kit.py` |
| R-EX-08 | `docs/EXAMPLES.md`, `docs/GETTING_STARTED.md` |
| R-EX-10 | `src/hds/examples/flatsat`, `pyproject.toml` |
| R-EX-11 | `src/hds/examples/flatsat/config` |
| R-EX-12 | `src/hds/examples/flatsat` |
| R-EX-13 | `src/hds/examples/flatsat`, `hds.example_copy` |
| R-EX-14 | `docs/EXAMPLES.md` |
| R-TRACE-01 | `docs/traceability.csv` |
| R-TRACE-02 | `tools/components.py` |
| R-MET-01 | `tools/metrics.py` |
| R-FILE-01 | `src/hds/meta`, `hds.adapter`, `src/hds/yaml_writer` |
| R-FILE-02 | `hds.files`, `src/hds/yaml_writer` |
| R-FILE-03 | `hds.files`, `hds.gui.main_window` |
| R-FILE-04 | `src/hds/meta`, `hds.adapter`, `src/hds/config` |
| R-FILE-05 | `hds.files`, `hds.gui.commands`, `hds.gui.main_window` |
| R-FILE-06 | `src/hds/yaml_writer`, `hds.adapter` |
| R-ROWS-01 | `hds.pin_rows`, `src/hds/meta`, `src/hds/yaml_writer` |
| R-ROWS-02 | `hds.drc.standard_rules`, `hds.pin_rows` |
| R-ROWS-03 | `hds.wires_io` |
| R-ROWS-04 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-FACE-01 | `hds.pin_face` |
| R-FACE-02 | `hds.pin_face` |
| R-FACE-03 | `hds.pin_face` |
| R-FACE-04 | `hds.pin_face`, `hds.gui.pin_face_view` |
| R-FACE-05 | `hds.pin_face`, `hds.gui.theme.tokens` |
| R-FACE-06 | `hds.gui.pin_face_view`, `hds.gui.inspector` |
| R-FACE-07 | `hds.gui.pin_face_view` |
| R-FACE-08 | `hds.gui.pin_face_view`, `hds.gui.inspector` |
| R-FACE-09 | `hds.gui.pin_face_view`, `hds.gui.inspector` |
| R-OVW-01 | `hds.overview`, `hds.overview_pdf`, `CLAUDE.md` |
| R-OVW-02 | `hds.overview` |
| R-OVW-03 | `hds.overview`, `hds.overview_pdf`, `hds.gui.theme.tokens` |
| R-OVW-04 | `hds.overview`, `src/hds/ods/layout53` |
| R-OVW-05 | `hds.overview` |
| R-OVW-06 | `hds.overview_pdf`, `hds.block_outputs.pdf_writer` |
| R-OVW-07 | `hds.export`, `hds.cli.harness_commands`, `hds.project_export`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-OVW-08 | `docs/example_coverage.csv` |
| R-OVW-09 | `hds.gui.overview_view`, `hds.gui.edit_commands`, `hds.gui.main_window` |
| R-OVW-10 | `hds.gui.overview_view` |
| R-OVW-11 | `hds.gui.overview_view` |
| R-OVW-12 | `hds.gui.export_dialog` |
| R-VISG-30 | `hds.gui.overview_view` |
| R-VISG-31 | `hds.gui.overview_view` |
| R-VISG-32 | `hds.gui.pin_face_view` |
| R-VISG-33 | `hds.overview_pdf` |
| R-VISG-34 | `hds.overview_pdf`, `hds.block_outputs.pdf_writer`, `hds.block_outputs.base` |
| R-VISG-35 | `hds.overview` |
| R-TPLFIX-01 | `hds.harness_sides`, `src/hds/ods/layout53`, `hds.overview` |
| R-TPLFIX-02 | `src/hds/ods/verify53` |
| R-TPLFIX-03 | `hds.drc.review_rules`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-TPLFIX-04 | `src/hds/meta`, `hds.gui.inspector`, `hds.gui.strings` |
| R-TPLFIX-05 | `hds.harness_sides`, `src/hds/ods/verify53` |
| R-TPLFIX-06 | `hds.overview`, `hds.overview_pdf`, `hds.gui.overview_view` |
| R-TPLFIX-07 | `hds.overview` |
| R-TPLFIX-08 | `hds.overview`, `hds.overview_pdf` |
| R-TPLFIX-09 | `hds.pin_face` |
| R-TPLFIX-10 | `hds.pin_face`, `hds.overview`, `hds.gui.pin_face_view` |
| R-TPLFIX-11 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPLFIX-12 | `docs/example_coverage.csv`, `tools/flatsat_example.py`, `src/hds/examples/flatsat/W201.meta.yaml` |
| R-TPLFIX-90 | `hds.gui.harness_arrange`, `hds.gui.harness_canvas`, `hds.gui.edit_commands`, `hds.gui.window_actions`, `hds.gui.strings` |
| R-TPLFIX-91 | `hds.gui.harness_canvas` |
| R-TPLFIX-92 | `hds.gui.harness_canvas` |
| R-TPLFIX-93 | `hds.gui.harness_arrange`, `hds.harness_sides` |
| R-TPLFIX-94 | `hds.gui.harness_canvas` |
| R-TPLFIX-95 | `hds.gui.wires_table` |
| R-FACE-10 | `hds.gui.pin_face_view` |
| R-PLAN-01 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-PLAN-02 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-PLAN-03 | `src/hds/ods/plan`, `src/hds/config`, `hds.drc.parts` |
| R-PLAN-04 | `src/hds/meta`, `src/hds/config`, `src/hds/ods/plan`, `hds.gui.inspector`, `hds.schema`, `src/hds/ods/verify` |
| R-PLAN-05 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-PLAN-06 | `src/hds/ods/plan`, `src/hds/ods/verify`, `hds.ods.odf` |
| R-DRC-01 | `hds.drc.context`, `hds.drc.report`, `hds.gui.dialogs` |
| R-DRC-02 | `hds.drc.context`, `hds.drc.electrical`, `hds.drc.build_rules` |
| R-DRC-03 | `hds.drc.electrical`, `hds.drc.context` |
| R-DRC-04 | `hds.drc.rules` |
| R-DRC-05 | `hds.drc.build_rules`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-DRC-06 | `hds.drc.rules`, `hds.drc.numbers`, `hds.drc.parts` |
| R-DRC-07 | `src/hds/meta`, `hds.drc.rules`, `hds.wires_io`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-DRC-08 | `hds.drc.build_rules` |
| R-DRC-09 | `src/hds/meta`, `hds.drc.build_rules`, `src/hds/cli` |
| R-CON-01 | `hds.gui.lookup` |
| R-CON-02 | `hds.gui.lookup` |
| R-CON-03 | `hds.gui.lookup` |
| R-CON-04 | `hds.gui.strings`, `hds.gui.edit_dialogs` |
| R-CFG-01 | `src/hds/config`, `src/hds/cli`, `hds.gui.dialogs` |
| R-CFG-02 | `hds.schema`, `src/hds/meta`, `src/hds/config` |
| R-CFG-03 | `src/hds/config`, `hds.wires_io`, `hds.gui.wires_table` |
| R-CFG-04 | `hds.drc.parts`, `src/hds/config`, `hds.gui.dialogs` |
| R-LIB-01 | `src/hds/library`, `src/hds/yaml_writer`, `src/hds/config`, `src/hds/cli` |
| R-LIB-02 | `hds.gui.library_window`, `hds.gui.main_window` |
| R-OFF-01 | `tools/offline_audit.py`, `tools/offline_audit_allow.json`, `tools/release_bundle.py`, `.github/workflows/release.yml` |
| R-OFF-02 | `tools/offline_audit.py`, `tools/offline_audit_allow.json` |
| R-OFF-03 | `tools/freeze.py`, `tools/build_installer.py`, `hds.gui.dialogs`, `hds.gui.manual_window` |
| R-OFF-04 | `tools/offline_audit_windows.py`, `.github/workflows/offline-audit.yml` |
| R-OFF-10 | `tools/offline_audit_windows.py` |
| R-OFF-11 | `tools/offline_audit_windows.py` |
| R-OFF-12 | `tools/offline_audit_windows.py` |
| R-OFF-13 | `tools/offline_audit_windows.py` |
| R-PERF-01 | `tools/make_large_harness.py`, `hds.adapter`, `src/hds/ods/plan`, `src/hds/ods/verify`, `hds.ods.odf`, `.github/workflows/ci.yml` |
| R-PERF-02 | `hds.gui.harness_canvas`, `hds.gui.wires_table`, `hds.gui.commands`, `src/hds/yaml_writer`, `hds.wires_io` |
| R-USE-01 | `tools/usability_kit.py` |
| R-USE-02 | `tools/usability_kit.py` |
| R-USE-03 | `tools/usability_kit.py` |
| R-USE-04 | `tools/usability_kit.py` |
| R-USE-05 | `tools/usability_kit.py`, `src/hds/examples/flatsat` |
| R-USE-06 | `docs/GETTING_STARTED.md`, `tools/usability_kit.py` |
| R-USE-07 | `tools/release_bundle.py`, `tools/usability_kit.py` |
| R-USE-08 | `tools/usability_kit.py` |
| R-USE-09 | `tools/release_bundle.py`, `.github/workflows/release.yml` |
| R-USE-10 | `tools/usability_kit.py`, `docs/GETTING_STARTED.md` |
| R-USE-11 | `docs/GETTING_STARTED.md` |
| R-USE-12 | `tools/usability_kit.py`, `src/hds/examples/flatsat` |
| R-USE-13 | `tools/usability_kit.py` |
| R-USE-14 | `tools/usability_kit.py` |
| R-USE-15 | `hds.gui.signal_rename_dialog`, `hds.gui.project_diff_dialog` |
| R-USE-16 | `tools/usability_kit.py` |
| R-USE-17 | `tools/usability_kit.py` |
| R-USE-18 | `tools/usability_kit.py` |
| R-USE-19 | `tools/usability_kit.py` |
| R-USE-20 | `hds.gui.proposal_dialog`, `hds.gui.types_dialog`, `hds.gui.standards_dialog` |
| R-META-01 | `src/hds/meta`, `hds.schema`, `hds.diff` |
| R-CFG-05 | `src/hds/config`, `hds.adapter`, `hds.provenance`, `hds.drc.report`, `src/hds/ods/plan`, `src/hds/ods/verify`, `src/hds/cli` |
| R-DRC-10 | `hds.drc.rules`, `src/hds/meta` |
| R-LIB-03 | `src/hds/library`, `src/hds/config`, `src/hds/cli` |
| R-LIB-04 | `src/hds/library`, `src/hds/cli` |
| R-TPLFIX-41 | `hds.pin_words`, `src/hds/config` |
| R-TPLFIX-42 | `hds.library.device_import`, `hds.cli.library_commands`, `hds.gui.device_window` |
| R-TPLFIX-43 | `hds.pin_words`, `hds.library.device_import`, `hds.gui.pin_table` |
| R-TPLFIX-70 | `hds.pin_words`, `src/hds/meta`, `src/hds/config`, `hds.gui.strings` |
| R-TPLFIX-71 | `hds.drc.electrical` |
| R-TPLFIX-72 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPLFIX-73 | `tools/flatsat_example.py`, `docs/example_coverage.csv`, `src/hds/examples/flatsat/W107.meta.yaml` |
| R-HARN-01 | `src/hds/yaml_writer`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-LIB-05 | `src/hds/library`, `src/hds/cli` |
| R-LIB-10 | `src/hds/library`, `src/hds/cli` |
| R-LIB-11 | `src/hds/library`, `hds.sexpr` |
| R-LIB-12 | `src/hds/library` |
| R-LIB-13 | `src/hds/library` |
| R-LIB-14 | `src/hds/config`, `src/hds/cli` |
| R-LIB-15 | `src/hds/cli`, `src/hds/library` |
| R-PLAN-07 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-PLAN-08 | `src/hds/config`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-DRC-11 | `hds.drc.review_rules`, `hds.drc` |
| R-CFG-06 | `src/hds/config`, `hds.drc.review_rules`, `hds.schema` |
| R-GUI-21 | `hds.gui.device_window`, `hds.gui.main_window`, `src/hds/library` |
| R-GUI-22 | `hds.gui.device_window`, `src/hds/library` |
| R-GUI-23 | `hds.gui.edit_dialogs`, `hds.gui.main_window`, `hds.gui.commands`, `hds.gui.inspector` |
| R-GUI-24 | `hds.gui.inspector`, `hds.gui.pin_table`, `hds.gui.main_window`, `hds.gui.harness_canvas` |
| R-GUI-25 | `hds.gui.library_window`, `hds.gui.main_window`, `src/hds/library` |
| R-GUI-30 | `hds.gui.device_window`, `hds.gui.strings` |
| R-GUI-31 | `hds.gui.device_window`, `src/hds/library`, `src/hds/config` |
| R-GUI-32 | `hds.gui.device_window`, `src/hds/library` |
| R-GUI-33 | `hds.gui.device_window`, `hds.gui.strings` |
| R-GUI-40 | `hds.gui.main_window`, `hds.gui.harness_canvas`, `hds.clipboard` |
| R-GUI-41 | `hds.gui.main_window`, `hds.gui.wires_table` |
| R-GUI-42 | `hds.gui.main_window`, `hds.gui.harness_canvas` |
| R-GUI-43 | `hds.gui.edit_dialogs`, `hds.gui.main_window`, `hds.gui.harness_canvas` |
| R-GUI-44 | `hds.gui.harness_canvas`, `hds.gui.edit_dialogs`, `hds.gui.main_window` |
| R-GUI-45 | `hds.gui.library_window`, `src/hds/library` |
| R-GUI-46 | `hds.gui.main_window`, `hds.gui.strings`, `hds.gui.edit_dialogs` |
| R-GUI-47 | `hds.gui.harness_canvas`, `hds.gui.wires_table` |
| R-GUI-48 | `hds.gui.harness_canvas`, `hds.gui.inspector` |
| R-PLAN-20 | `src/hds/ods/layout53`, `src/hds/ods/plan` |
| R-PLAN-21 | `src/hds/ods/layout53` |
| R-PLAN-22 | `src/hds/ods/layout53` |
| R-PLAN-23 | `src/hds/ods/layout53` |
| R-PLAN-24 | `src/hds/ods/layout53` |
| R-PLAN-25 | `src/hds/ods/layout53`, `hds.ods.odf` |
| R-PLAN-26 | `src/hds/ods/layout53` |
| R-PLAN-27 | `src/hds/ods/layout53` |
| R-PLAN-28 | `src/hds/ods/plan`, `src/hds/ods/layout53` |
| R-PLAN-29 | `src/hds/ods/verify53`, `src/hds/ods/verify` |
| R-LIB-20 | `src/hds/tool_import` |
| R-LIB-21 | `src/hds/tool_import`, `src/hds/cli` |
| R-LIB-22 | `src/hds/tool_import` |
| R-LIB-23 | `src/hds/tool_import` |
| R-LIB-24 | `src/hds/tool_import`, `src/hds/cli` |
| R-LIB-25 | `src/hds/tool_import` |
| R-LIB-26 | `src/hds/cli`, `docs/CLI.md` |
| R-GUI-50 | `hds.pin_matrix`, `hds.gui.pin_matrix_tab`, `hds.gui.main_window` |
| R-GUI-51 | `hds.gui.pin_matrix_tab` |
| R-GUI-52 | `hds.gui.pin_table`, `hds.gui.inspector`, `hds.gui.cell_table` |
| R-GUI-53 | `hds.gui.inspector`, `src/hds/yaml_writer` |
| R-GUI-54 | `hds.gui.tool_import_gui`, `hds.gui.commands`, `hds.gui.main_window`, `src/hds/tool_import` |
| R-GUI-55 | `hds.gui.tool_import_gui`, `src/hds/tool_import` |
| R-GUI-56 | `hds.gui.strings`, `hds.gui.inspector`, `hds.gui.main_window`, `hds.gui.pin_matrix_tab` |
| R-CFG-07 | `src/hds/config`, `hds.gui.lookup`, `hds.schema` |
| R-CFG-08 | `hds.gui.inspector`, `hds.gui.pin_table`, `hds.gui.cell_table`, `hds.gui.main_window`, `hds.gui.strings` |
| R-PLAN-30 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PLAN-31 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-PLAN-32 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-PLAN-33 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PLAN-34 | `src/hds/ods/plan`, `hds.pin_matrix`, `src/hds/ods/verify` |
| R-PLAN-35 | `src/hds/ods/plan`, `src/hds/ods/layout53`, `src/hds/ods/verify` |
| R-PLAN-36 | `src/hds/ods/plan`, `hds.pin_matrix` |
| R-PLAN-37 | `src/hds/ods/verify` |
| R-PLAN-40 | `src/hds/config`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PLAN-41 | `src/hds/config`, `src/hds/ods/layout53` |
| R-PLAN-42 | `src/hds/config` |
| R-PLAN-43 | `src/hds/meta`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PLAN-44 | `src/hds/meta`, `src/hds/library`, `hds.drc.library_rules` |
| R-PLAN-50 | `src/hds/meta` |
| R-PLAN-51 | `src/hds/ods/plan`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PLAN-52 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PLAN-53 | `src/hds/ods/layout53`, `src/hds/ods/verify53`, `hds.config.base`, `hds.config.value_checks`, `hds.config.labels` |
| R-PLAN-54 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PLAN-55 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PLAN-56 | `src/hds/vocabulary`, `hds.yaml_writer.connectors`, `hds.gui.edit_commands` |
| R-PLAN-57 | `hds.cli.types_commands`, `hds.types_edit` |
| R-PLAN-58 | `hds.gui.inspector`, `hds.gui.strings` |
| R-PLAN-59 | `hds.gui.types_dialog`, `hds.gui.strings`, `src/hds/examples/flatsat/config/types.json`, `docs/example_coverage.csv` |
| R-CORE-31 | `hds.adapter`, `src/hds/yaml_writer`, `hds.wires_io` |
| R-CORE-32 | `src/hds/yaml_writer`, `hds.wires_io` |
| R-CORE-33 | `src/hds/yaml_writer`, `hds.wires_io`, `src/hds/tool_import` |
| R-CORE-34 | `src/hds/yaml_writer`, `hds.wires_io` |
| R-CORE-35 | `hds.pins`, `hds.wires_io` |
| R-CORE-36 | `hds.wires_io` |
| R-DRC-20 | `hds.drc.electrical` |
| R-TPLFIX-20 | `hds.drc.electrical`, `hds.drc.context` |
| R-TPLFIX-21 | `hds.drc.electrical` |
| R-TPLFIX-74 | `hds.signal_names`, `hds.drc.context` |
| R-TPLFIX-75 | `hds.gui.lookup` |
| R-TPLFIX-76 | `hds.signal_names`, `hds.drc.electrical` |
| R-TPLFIX-22 | `hds.drc.report`, `hds.drc.review_rules`, `hds.drc` |
| R-TPLFIX-23 | `hds.drc.report` |
| R-TPLFIX-24 | `hds.gui.check_dialog`, `hds.gui.dialogs`, `hds.gui.strings` |
| R-DRC-21 | `hds.drc.review_rules` |
| R-DRC-22 | `hds.drc.electrical`, `hds.drc.context` |
| R-DRC-23 | `hds.drc.review_rules`, `hds.drc.electrical`, `hds.drc.rules` |
| R-DRC-24 | `src/hds/meta`, `hds.drc.report`, `hds.schema` |
| R-DRC-25 | `hds.drc.rules`, `hds.drc.standard_rules`, `src/hds/config` |
| R-DRC-26 | `src/hds/meta` |
| R-DRC-27 | `hds.vocabulary.base`, `hds.vocabulary.reading`, `hds.vocabulary.writing`, `hds.vocabulary.edits` |
| R-DRC-28 | `hds.drc.diagram_rules`, `hds.drc`, `hds.config.base` |
| R-DRC-29 | `hds.drc.diagram_rules` |
| R-DRC-30 | `hds.drc.diagram_rules` |
| R-DRC-31 | `hds.drc.diagram_rules` |
| R-DRC-32 | `hds.cli.types_commands` |
| R-DRC-33 | `hds.gui.types_dialog`, `hds.gui.strings` |
| R-DRC-34 | `hds.gui.block_properties`, `src/hds/examples/flatsat/config/types.json` |
| R-BLD-01 | `tools/release_gate.py`, `.github/workflows/release.yml`, `.github/workflows/ci.yml` |
| R-BLD-02 | `packaging/frozen_entry.py`, `.github/workflows/ci.yml` |
| R-BLD-03 | `tools/pins.py`, `tools/freeze.py`, `.github/workflows/ci.yml`, `.github/workflows/release.yml` |
| R-BLD-04 | `tools/freeze.py`, `tools/gen_sbom.py`, `tools/check_vulnerabilities.py`, `.github/workflows/release.yml` |
| R-BLD-05 | `tools/freeze.py`, `packaging/licences/windows` |
| R-BLD-06 | `.github/SECURITY.md`, `.github/workflows/release.yml` |
| R-BLD-07 | `pyproject.toml`, `.github/workflows/ci.yml`, `tools/offline_audit_allow.json` |
| R-BLD-08 | `pyproject.toml`, `.github/workflows/ci.yml` |
| R-BLD-09 | `pyproject.toml` |
| R-BLD-10 | `tools/freeze.py` |
| R-BLD-11 | `tools/build_installer.py` |
| R-BLD-12 | `tests/test_performance.py`, `.github/workflows/ci.yml` |
| R-BLD-13 | `tools/offline_audit.py`, `tools/offline_audit_allow.json` |
| R-BLD-14 | `.github/workflows/real-platform.yml` |
| R-BLD-15 | `tests/test_no_fixed_waits.py` |
| R-BLD-16 | `tests/gui/test_preview_wireviz.py`, `hds.gui.preview_pane` |
| R-BLD-17 | `tools/offline_audit.py` |
| R-BLD-18 | `tools/build_installer.py` |
| R-BLD-19 | `.github/workflows/ci.yml` |
| R-BLD-20 | `pyproject.toml`, `.github/workflows/ci.yml`, `.github/workflows/release-check.yml`, `.github/workflows/release.yml`, `tools/build_pdfs.py`, `README.md`, `CONTRIBUTING.md`, `docs/GETTING_STARTED.md` |
| R-BLD-21 | `tools/offline_audit.py` |
| R-BLD-22 | `.github/workflows/ci.yml` |
| R-BLD-24 | `pyproject.toml`, `packaging/constraints.txt`, `hds.gui` |
| R-BLD-25 | `hds.export` |
| R-BLD-27 | `.github/workflows/ci.yml`, `.github/workflows/offline-audit.yml`, `packaging/constraints.txt` |
| R-BLD-28 | `tests/gui/conftest.py` |
| R-GUI-70 | `hds.gui.dialogs`, `hds.gui.main_window`, `hds.gui.wires_table` |
| R-GUI-71 | `hds.gui.main_window`, `hds.gui.dialogs`, `hds.gui.strings` |
| R-GUI-72 | `hds.gui.commands`, `hds.gui.inspector`, `hds.gui.wires_table`, `hds.gui.strings` |
| R-GUI-73 | `hds.gui.main_window`, `hds.gui.inspector`, `hds.gui.commands` |
| R-GUI-74 | `hds.gui.inspector`, `hds.gui.wires_table`, `hds.gui.commands`, `hds.gui.strings` |
| R-GUI-75 | `hds.gui.main_window`, `hds.gui.wires_table`, `hds.gui.strings` |
| R-GUI-76 | `hds.gui.main_window`, `hds.gui.harness_canvas` |
| R-GUI-77 | `hds.gui.main_window` |
| R-GUI-78 | `hds.gui.dialogs` |
| R-GUI-79 | `tests/gui/conftest.py` |
| R-CORE-40 | `hds.pin_rows`, `hds.drc.report`, `src/hds/ods/plan`, `hds.pin_matrix`, `hds.diff`, `src/hds/meta`, `src/hds/library` |
| R-CORE-41 | `hds.adapter`, `hds.drc.review_rules` |
| R-CORE-42 | `hds.files`, `src/hds/yaml_writer` |
| R-CORE-43 | `hds.files`, `src/hds/ods/plan`, `src/hds/yaml_writer`, `hds.provenance`, `hds.export` |
| R-CORE-44 | `hds.adapter` |
| R-CORE-45 | `hds.adapter`, `hds.export` |
| R-CORE-46 | `src/hds/yaml_writer` |
| R-CORE-47 | `src/hds/library` |
| R-CORE-48 | `hds.wires_io` |
| R-CORE-49 | `src/hds/tool_import`, `src/hds/yaml_writer` |
| R-OUT-04 | `hds.export`, `src/hds/cli`, `hds.gui.dialogs` |
| R-OUT-05 | `hds.export`, `hds.provenance` |
| R-OUT-06 | `src/hds/cli`, `hds.gui.dialogs` |
| R-OUT-07 | `hds.export`, `hds.provenance`, `src/hds/cli`, `hds.gui.dialogs` |
| R-OUT-08 | `hds.provenance`, `hds.export` |
| R-OUT-09 | `hds.export`, `src/hds/cli`, `hds.gui.app` |
| R-OUT-10 | `hds.gui.dialogs` |
| R-OUT-11 | `hds.export` |
| R-OUT-12 | `hds.export`, `hds.gui.dialogs` |
| R-GUI-80 | `hds.gui.config_dialog`, `hds.gui.main_window` |
| R-GUI-81 | `hds.gui.preview_pane` |
| R-GUI-82 | `hds.gui.untitled`, `hds.gui.main_window` |
| R-GUI-83 | `hds.gui.harness_canvas`, `hds.gui.dialogs` |
| R-GUI-84 | `hds.gui.main_window`, `hds.gui.icons` |
| R-GUI-85 | `hds.gui.main_window`, `hds.gui.harness_canvas` |
| R-GUI-86 | `hds.gui.inspector`, `hds.gui.strings`, `hds.gui.wires_table` |
| R-GUI-87 | `hds.gui.harness_canvas`, `hds.gui.main_window` |
| R-GUI-88 | `hds.gui.app`, `hds.gui.inspector`, `hds.gui.icons` |
| R-GUI-89 | `hds.gui.dialogs` |
| R-GUI-90 | `hds.gui.tool_import_gui`, `src/hds/tool_import` |
| R-GUI-91 | `hds.gui.main_window`, `hds.gui.dialogs`, `hds.gui.strings` |
| R-GUI-92 | `hds.gui.dialogs`, `hds.verify_icd` |
| R-GUI-93 | `hds.gui.dialogs`, `hds.gui.main_window` |
| R-GUI-94 | `hds.gui.dialogs` |
| R-GUI-95 | `hds.gui.dialogs`, `hds.gui.main_window` |
| R-GUI-96 | `hds.gui.dialogs` |
| R-GUI-97 | `hds.gui.dialogs` |
| R-GUI-98 | `hds.gui.dialogs`, `src/hds/config` |
| R-GUI-99 | `hds.gui.strings`, `hds.gui.dialogs` |
| R-DOC-02 | `docs/GETTING_STARTED.md` |
| R-DOC-03 | `docs/GETTING_STARTED.md`, `hds.pins` |
| R-DOC-04 | `README.md`, `CONTRIBUTING.md` |
| R-DOC-05 | `docs/CLI.md`, `src/hds/ods/plan` |
| R-DOC-06 | `docs/requirements_5.3_map.csv`, `hds.gui.block_editor` |
| R-DOC-07 | `docs/requirements_5.3_map.csv`, `hds.drc.release` |
| R-DOC-08 | `docs/requirements_5.3_map.csv`, `hds.drc.library_rules`, `hds.block_harness` |
| R-DOC-09 | `docs/requirements_5.3_map.csv` |
| R-FILE-07 | `hds.files` |
| R-REL-01 | `hds.drc.release`, `src/hds/cli`, `hds.export` |
| R-REL-02 | `hds.drc.release`, `hds.drc` |
| R-REL-03 | `src/hds/cli`, `hds.diff` |
| R-REL-04 | `hds.gui.dialogs` |
| R-OUT-13 | `hds.export`, `src/wireviz/Harness.py` |
| R-LIB-30 | `src/hds/meta`, `src/hds/library` |
| R-LIB-31 | `hds.drc.library_rules` |
| R-LIB-32 | `src/hds/library`, `src/hds/cli` |
| R-LIB-33 | `hds.gui.library_window` |
| R-LIB-34 | `hds.provenance`, `src/hds/config`, `hds.drc.library_rules` |
| R-LIB-35 | `hds.provenance`, `src/hds/cli`, `hds.gui.dialogs` |
| R-LIB-36 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-LIB-37 | `src/hds/meta`, `src/hds/library`, `hds.drc.library_rules` |
| R-LIB-38 | `hds.drc.library_rules` |
| R-LIB-39 | `src/hds/library` |
| R-LIB-40 | `src/hds/cli` |
| R-LIB-41 | `hds.gui.library_window`, `hds.gui.strings` |
| R-LIB-42 | `src/hds/library`, `tools/flatsat_example.py` |
| R-VER-01 | `hds.verify_icd`, `src/hds/cli` |
| R-VER-02 | `hds.verify_icd`, `hds.adapter` |
| R-VER-03 | `hds.verify_icd` |
| R-VER-04 | `hds.verify_icd`, `hds.wires_io`, `src/hds/library` |
| R-ACC-01 | `hds.gui.inspector`, `hds.gui.strings` |
| R-ACC-02 | `src/hds/yaml_writer` |
| R-PRJ-01 | `hds.connection_list`, `hds.verify_icd`, `src/hds/cli` |
| R-PRJ-02 | `hds.connection_list`, `src/hds/cli` |
| R-PRJ-03 | `hds.connection_list`, `hds.ods.table`, `src/hds/cli` |
| R-PRJ-04 | `hds.connection_list`, `src/hds/cli` |
| R-PRJ-05 | `hds.interfaces` |
| R-PRJ-06 | `hds.interfaces` |
| R-PRJ-07 | `hds.interfaces`, `hds.connection_list` |
| R-PRJ-08 | `hds.interfaces` |
| R-PRJ-09 | `hds.interfaces`, `hds.ods.table`, `src/hds/cli` |
| R-PRJ-10 | `hds.interfaces`, `hds.schema`, `src/hds/cli` |
| R-PRJ-11 | `src/hds/cli`, `hds.interfaces` |
| R-PRJ-12 | `hds.interfaces` |
| R-PRJ-13 | `hds.project_status`, `src/hds/cli` |
| R-PRJ-14 | `hds.project_status`, `hds.provenance` |
| R-PRJ-15 | `hds.project_status`, `src/hds/cli` |
| R-PRJ-16 | `hds.project_status`, `hds.ods.table`, `src/hds/cli` |
| R-PRJ-17 | `src/hds/cli`, `hds.project_status` |
| R-IO-01 | `hds.wires_io`, `hds.odf_read` |
| R-IO-02 | `hds.wires_io`, `hds.odf_read` |
| R-IO-03 | `hds.odf_read`, `hds.wires_io`, `src/hds/cli` |
| R-IO-04 | `src/hds/cli`, `hds.wires_io` |
| R-IO-05 | `hds.verify_icd`, `hds.wires_io`, `src/hds/cli` |
| R-IO-06 | `hds.odf_read`, `src/hds/library`, `hds.wires_io` |
| R-IO-07 | `hds.odf_read` |
| R-IO-08 | `hds.wires_io`, `src/hds/cli` |
| R-IO-09 | `src/hds/library`, `hds.odf_read` |
| R-PRJ-18 | `hds.interface_changes`, `hds.git_show` |
| R-PRJ-19 | `hds.interface_changes` |
| R-PRJ-20 | `hds.interface_changes`, `hds.ods.table` |
| R-PRJ-21 | `src/hds/cli`, `hds.interface_changes` |
| R-BLK-01 | `CLAUDE.md`, `src/hds/blocks`, `src/hds/block_outputs` |
| R-BLK-02 | `src/hds/blocks` |
| R-BLK-03 | `src/hds/blocks`, `src/hds/block_outputs` |
| R-BLK-04 | `src/hds/blocks`, `src/hds/examples/system.blocks.yaml` |
| R-BLK-05 | `src/hds/blocks` |
| R-BLK-06 | `src/hds/blocks`, `src/hds/cli` |
| R-BLK-07 | `src/hds/block_outputs`, `src/hds/cli` |
| R-BLK-08 | `src/hds/block_outputs`, `src/hds/cli` |
| R-BLK-09 | `src/hds/meta`, `src/hds/config`, `hds.schema`, `docs/BLOCKS_FORMAT.md` |
| R-BLK-10 | `hds.gui.main_window`, `hds.gui.block_editor` |
| R-BLK-11 | `hds.gui.block_canvas`, `src/hds/block_outputs` |
| R-BLK-12 | `src/hds/block_edit`, `hds.gui.block_editor` |
| R-BLK-13 | `src/hds/block_edit`, `hds.gui.block_canvas` |
| R-BLK-14 | `hds.gui.block_canvas`, `hds.gui.block_editor` |
| R-BLK-15 | `hds.gui.block_editor` |
| R-BLK-16 | `src/hds/blocks`, `src/hds/block_edit`, `hds.gui.block_editor` |
| R-BLK-17 | `hds.gui.block_editor`, `hds.files` |
| R-BLK-18 | `hds.block_verify`, `src/hds/cli`, `hds.gui.block_editor` |
| R-BLK-19 | `hds.gui.block_editor` |
| R-BLK-20 | `src/hds/meta`, `hds.schema` |
| R-BLK-21 | `hds.drc.diagram_rules`, `hds.drc` |
| R-BLK-22 | `hds.drc.diagram_rules`, `hds.drc.release`, `hds.project_status` |
| R-BLK-23 | `hds.block_verify`, `src/hds/cli` |
| R-BLK-24 | `src/hds/block_outputs`, `hds.block_verify` |
| R-BLK-25 | `hds.gui.block_editor`, `hds.gui.block_canvas`, `hds.gui.main_window` |
| R-BLK-26 | `hds.block_harness` |
| R-BLK-27 | `hds.gui.block_editor`, `hds.gui.main_window` |
| R-BLK-28 | `hds.gui.main_window`, `hds.gui.block_editor` |
| R-BLK-29 | `hds.gui.inspector`, `hds.gui.main_window` |
| R-BLK-30 | `hds.block_changes`, `hds.git_show`, `src/hds/cli` |
| R-BLK-31 | `hds.block_changes` |
| R-BLK-32 | `hds.block_changes` |
| R-BLK-33 | `hds.block_changes`, `src/hds/cli` |
| R-BLK-34 | `hds.block_changes`, `src/hds/cli` |
| R-BLK-40 | `src/hds/block_outputs` |
| R-BLK-41 | `src/hds/block_outputs` |
| R-BLK-42 | `src/hds/block_outputs` |
| R-BLK-43 | `src/hds/cli`, `src/hds/block_outputs` |
| R-BLK-44 | `hds.gui.block_editor`, `hds.gui.block_canvas` |
| R-BUD-01 | `src/hds/config`, `hds.schema` |
| R-BUD-02 | `hds.budget` |
| R-BUD-03 | `hds.budget` |
| R-BUD-04 | `hds.budget` |
| R-BUD-05 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-BUD-06 | `hds.project_status`, `hds.drc.parts`, `src/hds/cli` |
| R-BUD-07 | `src/hds/meta`, `hds.adapter`, `hds.schema` |
| R-BUD-08 | `hds.budget`, `hds.adapter` |
| R-BUD-09 | `hds.budget`, `src/hds/ods/plan` |
| R-BUD-10 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-BUD-11 | `hds.gui.inspector_sections`, `hds.gui.inspector_base`, `hds.yaml_writer.connectors` |
| R-BUD-12 | `src/hds/yaml_writer`, `hds.clipboard`, `hds.gui.edit_commands` |
| R-REQ-01 | `src/hds/meta`, `hds.schema` |
| R-REQ-02 | `hds.reqs`, `src/hds/cli` |
| R-REQ-03 | `hds.drc.req_rules`, `hds.drc` |
| R-REQ-04 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-REQ-05 | `hds.provenance`, `src/hds/ods/verify` |
| R-REQ-06 | `hds.trace`, `src/hds/cli` |
| R-REQ-07 | `src/hds/cli` |
| R-REQ-08 | `hds.gui.inspector`, `hds.gui.strings` |
| R-REQ-10 | `src/hds/blocks` |
| R-REQ-11 | `src/hds/blocks` |
| R-REQ-12 | `src/hds/blocks`, `src/hds/cli` |
| R-REQ-13 | `src/hds/block_outputs` |
| R-REQ-14 | `hds.schema` |
| R-REQ-15 | `hds.trace` |
| R-REQ-16 | `hds.trace`, `src/hds/cli` |
| R-REQ-17 | `hds.project_report` |
| R-REQ-18 | `hds.gui.block_editor`, `hds.gui.strings` |
| R-REQ-19 | `hds.gui.block_editor` |
| R-RPT-01 | `hds.gui.main_window`, `hds.gui.dialogs`, `hds.gui.strings` |
| R-RPT-02 | `hds.project_report`, `hds.project_status`, `hds.interfaces` |
| R-RPT-03 | `hds.project_report`, `hds.trace`, `hds.block_verify` |
| R-RPT-04 | `hds.project_report` |
| R-RPT-05 | `hds.gui.dialogs`, `hds.gui.strings` |
| R-BLK-50 | `hds.block_verify` |
| R-BLK-51 | `hds.block_verify`, `hds.project_report` |
| R-BLK-52 | `src/hds/block_outputs`, `hds.block_verify` |
| R-BLK-53 | `hds.gui.block_editor`, `hds.gui.strings` |
| R-BLK-54 | `hds.block_verify` |
| R-PRJ-30 | `src/hds/meta`, `hds.schema`, `hds.drc.build_rules` |
| R-PRJ-31 | `hds.inline` |
| R-PRJ-32 | `hds.connection_list`, `hds.interfaces`, `hds.schema` |
| R-PRJ-33 | `hds.block_verify`, `hds.drc.diagram_rules` |
| R-PRJ-34 | `hds.project_status` |
| R-PRJ-35 | `hds.interface_changes` |
| R-PRJ-36 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-PRJ-37 | `hds.gui.inspector`, `hds.gui.strings` |
| R-TYP-01 | `src/hds/blocks`, `src/hds/block_outputs`, `src/hds/vocabulary` |
| R-TYP-02 | `src/hds/vocabulary`, `hds.schema` |
| R-TYP-03 | `src/hds/meta`, `src/hds/config`, `src/hds/ods/plan`, `src/hds/ods/verify`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TYP-04 | `hds.types_edit`, `src/hds/vocabulary` |
| R-TYP-05 | `src/hds/cli` |
| R-TYP-06 | `hds.gui.types_dialog`, `hds.gui.block_editor`, `hds.gui.inspector`, `hds.gui.edit_dialogs`, `hds.gui.main_window` |
| R-TYP-07 | `src/hds/vocabulary`, `src/hds/meta`, `src/hds/ods/plan`, `src/hds/ods/verify`, `src/hds/yaml_writer` |
| R-TYP-08 | `hds.drc.build_rules` |
| R-TYP-09 | `hds.types_edit`, `src/hds/cli`, `hds.gui.types_dialog`, `hds.gui.inspector` |
| R-TYP-10 | `src/hds/config`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-TYP-11 | `src/hds/config` |
| R-STD-01 | `hds.standards` |
| R-STD-02 | `hds.standards` |
| R-STD-03 | `hds.standards`, `src/hds/cli` |
| R-STD-04 | `hds.gui.standards_dialog`, `hds.gui.main_window` |
| R-BLK-60 | `hds.gui.main_window`, `hds.gui.icons` |
| R-BLK-61 | `hds.gui.main_window` |
| R-BLK-62 | `hds.gui.main_window`, `hds.gui.app` |
| R-BLK-63 | `hds.gui.main_window` |
| R-VIS-01 | `hds.gui.theme.qss`, `src/hds/gui/resources/chevron-down.svg`, `src/hds/gui/resources/chevron-up.svg` |
| R-VIS-02 | `hds.gui.theme.style` |
| R-VIS-03 | `hds.gui.dialogs` |
| R-VIS-04 | `hds.gui.dialogs`, `hds.gui.edit_dialogs`, `hds.gui.types_dialog`, `hds.gui.standards_dialog` |
| R-VIS-05 | `hds.gui.inspector`, `hds.gui.main_window` |
| R-VIS-06 | `hds.gui.wires_table`, `hds.gui.strings`, `hds.gui.device_window`, `hds.gui.library_window` |
| R-VIS-07 | `hds.gui.harness_canvas` |
| R-VIS-08 | `hds.gui.app`, `hds.gui.main_window` |
| R-BLK-64 | `hds.gui.system_tab`, `hds.gui.main_window` |
| R-BLK-65 | `hds.gui.system_tab`, `hds.gui.main_window` |
| R-BLK-66 | `hds.gui.system_tab`, `hds.gui.block_editor`, `hds.gui.block_canvas` |
| R-BLK-67 | `hds.gui.system_tab` |
| R-BLK-68 | `hds.block_ports` |
| R-BLK-69 | `hds.gui.block_canvas`, `hds.gui.block_editor`, `hds.gui.system_tab` |
| R-BLK-70 | `hds.gui.block_canvas`, `hds.block_ports` |
| R-BLK-71 | `hds.gui.block_editor`, `hds.gui.system_tab` |
| R-BLK-72 | `hds.gui.main_window`, `hds.gui.system_tab`, `hds.gui.block_editor` |
| R-VIS-09 | `hds.gui.block_canvas` |
| R-VIS-10 | `src/hds/block_outputs` |
| R-VIS-11 | `src/hds/block_outputs` |
| R-VIS-12 | `hds.gui.block_canvas` |
| R-VIS-13 | `hds.gui.icons`, `hds.gui.block_editor`, `hds.gui.theme.qss` |
| R-VIS-14 | `hds.gui.block_editor` |
| R-VIS-15 | `hds.gui.block_canvas` |
| R-UX-20 | `hds.gui.wires_table` |
| R-UX-21 | `hds.gui.wires_table` |
| R-UX-22 | `hds.gui.wires_table` |
| R-UX-23 | `hds.gui.wires_table`, `hds.gui.edit_dialogs` |
| R-UX-24 | `hds.gui.edit_dialogs`, `hds.gui.strings` |
| R-UX-25 | `hds.gui.edit_dialogs` |
| R-UX-26 | `hds.gui.pin_table` |
| R-UX-27 | `hds.gui.pin_matrix_tab` |
| R-UX-30 | `hds.gui.dialogs`, `hds.gui.edit_dialogs` |
| R-UX-31 | `hds.gui.edit_dialogs`, `hds.gui.main_window` |
| R-UX-32 | `hds.gui.main_window` |
| R-UX-33 | `hds.gui.main_window` |
| R-UX-34 | `hds.gui.dialogs`, `hds.gui.library_window` |
| R-VIS-16 | `hds.gui.block_editor`, `hds.block_verify` |
| R-VIS-17 | `hds.gui.icons`, `hds.gui.main_window`, `hds.gui.block_editor` |
| R-UX-10 | `hds.gui.main_window` |
| R-UX-11 | `hds.gui.inspector` |
| R-UX-12 | `hds.gui.harness_canvas`, `hds.gui.main_window` |
| R-UX-13 | `hds.gui.inspector` |
| R-UX-14 | `hds.gui.inspector`, `hds.gui.main_window` |
| R-UX-15 | `hds.gui.inspector`, `hds.gui.main_window` |
| R-UX-16 | `hds.gui.main_window`, `hds.gui.harness_canvas` |
| R-UX-01 | `hds.gui.dialogs` |
| R-UX-02 | `hds.gui.dialogs` |
| R-UX-03 | `hds.gui.dialogs`, `hds.gui.strings` |
| R-UX-04 | `hds.gui.dialogs` |
| R-UX-05 | `hds.adapter`, `hds.gui.dialogs` |
| R-UX-06 | `hds.gui.dialogs` |
| R-UX-40 | `hds.gui.wires_table` |
| R-UX-41 | `hds.gui.wires_table` |
| R-UX-42 | `hds.gui.main_window` |
| R-UX-43 | `hds.gui.main_window` |
| R-UX-44 | `hds.gui.wires_table` |
| R-UX-48 | `hds.gui.main_window`, `hds.gui.strings` |
| R-UX-49 | `hds.gui.main_window` |
| R-UX-50 | `hds.gui.main_window`, `hds.gui.preview_pane` |
| R-UX-51 | `hds.gui.command_search`, `hds.gui.main_window` |
| R-UX-52 | `docs/EXAMPLES.md` |
| R-UX-45 | `hds.gui.commands`, `hds.gui.harness_canvas`, `hds.gui.main_window` |
| R-UX-46 | `hds.gui.block_editor`, `hds.gui.block_canvas` |
| R-UX-47 | `hds.gui.main_window` |
| R-BLK-73 | `src/hds/blocks`, `hds.schema`, `src/hds/block_outputs` |
| R-BLK-74 | `src/hds/block_outputs` |
| R-BLK-75 | `hds.gui.block_editor`, `hds.gui.strings` |
| R-HOME-01 | `hds.gui.start_card` |
| R-HOME-02 | `hds.gui.start_card`, `hds.gui.main_window` |
| R-HOME-03 | `hds.gui.recent`, `hds.gui.start_card`, `hds.gui.main_window` |
| R-HOME-04 | `hds.gui.start_card` |
| R-HOME-05 | `hds.gui.start_card`, `hds.gui.main_window` |
| R-HOME-06 | `hds.gui.start_card` |
| R-HOME-07 | `hds.gui.start_card`, `hds.gui.main_window` |
| R-HOME-08 | `hds.gui.main_window` |
| R-BLK-76 | `src/hds/block_outputs` |
| R-BLK-77 | `hds.gui.block_canvas`, `src/hds/block_outputs` |
| R-BLK-78 | `src/hds/block_outputs` |
| R-POL-01 | `hds.gui.theme.style`, `hds.gui.theme.tokens` |
| R-POL-02 | `hds.gui.theme.manager`, `hds.gui.theme.tokens` |
| R-POL-03 | `hds.gui.main_window`, `hds.gui.block_editor` |
| R-POL-04 | `hds.gui.main_window` |
| R-POL-05 | `hds.gui.preview_pane` |
| R-POL-06 | `hds.gui.block_editor`, `hds.gui.icons` |
| R-POL-07 | `hds.gui.main_window`, `hds.gui.strings` |
| R-POL-08 | `hds.gui.command_search`, `hds.gui.main_window` |
| R-POL-09 | `hds.gui.status_fields`, `hds.gui.main_window` |
| R-BLK-80 | `hds.block_icons`, `src/hds/vocabulary` |
| R-BLK-81 | `src/hds/block_outputs` |
| R-BLK-82 | `hds.block_icons` |
| R-BLK-83 | `hds.block_icons`, `src/hds/blocks`, `tools/offline_audit.py` |
| R-BLK-84 | `hds.gui.block_canvas`, `hds.gui.block_editor`, `hds.gui.icons` |
| R-BLK-85 | `src/hds/examples/flatsat/config/types.json`, `src/hds/examples/flatsat/config/icons/breakout.svg`, `hds.example_copy` |
| R-BLK-86 | `src/hds/block_outputs` |
| R-BLK-87 | `src/hds/block_edit`, `hds.gui.block_canvas`, `hds.gui.block_editor` |
| R-BLK-88 | `hds.gui.block_editor`, `hds.gui.block_canvas`, `hds.gui.strings` |
| R-BLK-89 | `hds.gui.block_canvas` |
| R-BLK-90 | `src/hds/block_edit`, `hds.gui.block_canvas_commands`, `hds.gui.block_editor_actions` |
| R-BLK-91 | `src/hds/block_edit`, `hds.gui.strings` |
| R-BLK-92 | `src/hds/block_edit` |
| R-BLK-93 | `src/hds/block_edit`, `hds.gui.block_canvas_commands` |
| R-BLK-94 | `src/hds/block_edit` |
| R-BLK-95 | `hds.gui.block_canvas_commands`, `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-TYP-12 | `hds.gui.types_dialog`, `hds.types_edit` |
| R-TYP-13 | `src/hds/cli`, `hds.types_edit` |
| R-TYP-14 | `hds.standards` |
| R-AIT-01 | `hds.adapter`, `src/hds/yaml_writer`, `hds.export`, `src/hds/cli` |
| R-AIT-02 | `hds.gui.main_window`, `hds.gui.tool_import_gui`, `src/hds/tool_import` |
| R-AIT-03 | `src/hds/tool_import` |
| R-AIT-04 | `hds.adapter`, `src/hds/tool_import`, `src/hds/yaml_writer`, `hds.export`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-AIT-05 | `src/hds/tool_import`, `hds.gui.tool_import_gui`, `src/hds/cli` |
| R-AIT-06 | `src/hds/tool_import`, `hds.gui.tool_import_gui`, `src/hds/cli` |
| R-AIT-07 | `hds.gui.tool_import_gui`, `hds.gui.strings`, `src/hds/tool_import` |
| R-AIT-08 | `src/hds/tool_import`, `src/hds/cli` |
| R-AIT-09 | `src/hds/tool_import`, `src/hds/cli` |
| R-AIT-10 | `src/hds/cli` |
| R-AIT-11 | `src/hds/tool_import`, `src/hds/cli` |
| R-AIT-12 | `hds.gui.tool_import_gui`, `hds.gui.strings` |
| R-AIT-13 | `hds.gui.tool_import_gui`, `hds.gui.strings` |
| R-AIT-14 | `hds.gui.tool_import_gui`, `hds.gui.strings` |
| R-RED-01 | `src/hds/block_edit`, `hds.gui.block_dialogs`, `hds.gui.block_editor` |
| R-RED-02 | `src/hds/block_edit`, `hds.gui.block_dialogs` |
| R-RED-03 | `src/hds/block_edit` |
| R-RED-04 | `src/hds/block_edit`, `hds.gui.block_dialogs` |
| R-RED-05 | `hds.gui.block_editor`, `hds.gui.strings` |
| R-RED-06 | `hds.gui.block_editor` |
| R-RED-10 | `src/hds/blocks`, `hds.schema` |
| R-RED-11 | `src/hds/blocks` |
| R-RED-12 | `src/hds/blocks` |
| R-RED-13 | `src/hds/blocks` |
| R-RED-14 | `hds.block_verify` |
| R-RED-15 | `hds.project_status`, `hds.block_verify`, `src/hds/cli` |
| R-RED-16 | `hds.gui.block_canvas_commands`, `hds.gui.block_editor_actions`, `hds.gui.block_properties`, `hds.gui.block_highlight`, `hds.gui.strings` |
| R-RED-17 | `src/hds/block_edit`, `hds.gui.block_dialogs` |
| R-SUB-01 | `src/hds/block_edit`, `hds.gui.block_editor` |
| R-SUB-02 | `src/hds/block_edit` |
| R-SUB-03 | `src/hds/block_edit`, `hds.gui.block_dialogs` |
| R-SUB-04 | `src/hds/block_edit`, `hds.gui.block_dialogs` |
| R-SUB-05 | `src/hds/block_edit`, `hds.gui.block_dialogs` |
| R-SUB-06 | `hds.gui.block_dialogs`, `hds.gui.block_editor` |
| R-SUB-07 | `src/hds/block_edit`, `hds.gui.block_editor` |
| R-SUB-08 | `hds.gui.block_editor`, `hds.gui.strings` |
| R-SIG-01 | `hds.signal_names`, `hds.drc.context`, `hds.drc.electrical` |
| R-SIG-02 | `hds.signal_names`, `src/hds/config` |
| R-SIG-03 | `hds.signal_names`, `src/hds/config` |
| R-SIG-04 | `hds.signal_names`, `hds.drc.electrical` |
| R-SIG-05 | `hds.gui.lookup`, `hds.gui.edit_dialogs`, `hds.gui.main_window`, `hds.provenance` |
| R-REN-01 | `hds.project_rename` |
| R-REN-02 | `hds.project_rename`, `hds.types_edit` |
| R-REN-03 | `hds.project_rename` |
| R-REN-04 | `src/hds/cli`, `hds.project_rename` |
| R-REN-05 | `src/hds/cli`, `hds.project_rename` |
| R-REN-06 | `hds.project_rename` |
| R-REN-07 | `hds.gui.block_editor`, `hds.gui.carry_dialog`, `hds.project_rename` |
| R-REN-08 | `hds.gui.main_window`, `hds.gui.inspector`, `hds.gui.commands` |
| R-REN-09 | `hds.gui.main_window`, `hds.gui.system_tab` |
| R-LIB-50 | `src/hds/library` |
| R-LIB-51 | `src/hds/library` |
| R-LIB-52 | `src/hds/library` |
| R-LIB-53 | `hds.gui.device_window`, `hds.gui.main_window` |
| R-REQ-30 | `hds.gui.requirements_dialog`, `hds.reqs`, `hds.gui.main_window` |
| R-REQ-31 | `hds.gui.requirements_dialog`, `hds.reqs` |
| R-EXC-01 | `docs/example_coverage.csv`, `src/hds/examples/flatsat` |
| R-EXC-02 | `docs/example_coverage.csv` |
| R-EXC-03 | `tools/flatsat_example.py`, `src/hds/examples/flatsat/inputs` |
| R-EXC-04 | `src/hds/config`, `hds.gui.dialogs` |
| R-EXC-05 | `hds.gui.types_dialog` |
| R-EXC-06 | `hds.gui.inspector`, `hds.gui.metadata`, `src/hds/yaml_writer` |
| R-EXC-07 | `hds.drc.parts` |
| R-MAT-01 | `hds.drc.parts`, `hds.odf_read` |
| R-MAT-02 | `hds.drc.parts`, `hds.cli.config_commands`, `hds.gui.config_dialog` |
| R-MAT-03 | `hds.drc.parts`, `src/hds/config`, `hds.schema` |
| R-MAT-04 | `src/hds/config` |
| R-MAT-05 | `hds.drc.parts` |
| R-MAT-06 | `hds.gui.add_connector_dialog`, `hds.gui.dialogs` |
| R-MAT-07 | `hds.gui.edit_dialogs`, `hds.gui.edit_commands`, `hds.gui.file_commands` |
| R-MAT-08 | `tools/flatsat_example.py`, `hds.example_copy` |
| R-BOMR-01 | `hds.project_parts` |
| R-BOMR-02 | `hds.project_parts` |
| R-BOMR-03 | `hds.project_parts`, `hds.drc.parts` |
| R-TPLFIX-47 | `hds.project_parts` |
| R-BOMR-04 | `hds.cli.wires_commands`, `hds.project_parts` |
| R-BOMR-05 | `hds.project_report` |
| R-BOMR-06 | `hds.part_replace` |
| R-BOMR-07 | `hds.part_replace` |
| R-BOMR-08 | `hds.part_replace` |
| R-BOMR-09 | `hds.cli.parts_commands` |
| R-TPLFIX-40 | `hds.part_replace`, `hds.cli.parts_commands`, `hds.gui.project_parts_dialog` |
| R-TPLFIX-46 | `hds.drc.parts`, `hds.cli.config_commands`, `hds.gui.config_dialog` |
| R-TPLFIX-50 | `src/hds/vocabulary`, `hds.yaml_writer.connectors`, `hds.schema` |
| R-TPLFIX-51 | `hds.cli.types_commands`, `hds.types_edit` |
| R-TPLFIX-52 | `docs/GETTING_STARTED.md`, `src/hds/examples/flatsat/config/types.json`, `docs/example_coverage.csv` |
| R-TPLFIX-53 | `hds.family_gaps` |
| R-TPLFIX-54 | `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-TPLFIX-55 | `hds.family_gaps`, `src/hds/config` |
| R-TPLFIX-56 | `hds.cli.config_commands`, `hds.cli` |
| R-TPLFIX-57 | `hds.gui.types_dialog`, `hds.gui.edit_commands`, `hds.gui.strings` |
| R-TPLFIX-58 | `hds.gui.config_dialog`, `hds.gui.strings` |
| R-TPLFIX-59 | `hds.gui.config_dialog` |
| R-TPLFIX-80 | `src/hds/config`, `src/hds/ods/plan`, `src/hds/ods/verify53`, `hds.gui.harness_canvas`, `hds.gui.file_commands` |
| R-TPLFIX-81 | `src/hds/config`, `src/hds/examples/flatsat/config/kinds/Bench/plan.json`, `docs/example_coverage.csv` |
| R-TPLFIX-82 | `hds.connection_list`, `hds.interfaces` |
| R-TPLFIX-83 | `hds.interfaces`, `hds.schema` |
| R-TPLFIX-84 | `hds.workmanship`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-TPLFIX-85 | `hds.print_sheet`, `hds.harness_pdf`, `hds.export`, `hds.cli.harness_commands`, `hds.gui.pdf_option` |
| R-TPLFIX-86 | `hds.drc.print_rules`, `hds.adapter`, `hds.print_sheet` |
| R-TPLFIX-87 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-BOMR-10 | `hds.gui.project_parts_dialog`, `hds.gui.dialog_commands` |
| R-BOMR-11 | `hds.gui.project_parts_dialog` |
| R-BOMR-12 | `hds.drc.review_rules`, `hds.drc.release`, `src/hds/config` |
| R-EXC-08 | `src/hds/ods/verify` |
| R-PORT-01 | `src/hds/library`, `hds.gui.block_editor`, `hds.gui.block_dialogs` |
| R-PORT-02 | `src/hds/library`, `hds.block_ports`, `hds.block_harness` |
| R-PORT-03 | `src/hds/library`, `hds.gui.block_canvas`, `hds.gui.block_editor` |
| R-PORT-04 | `src/hds/library`, `hds.gui.block_editor` |
| R-PORT-05 | `src/hds/block_edit`, `hds.gui.block_canvas`, `hds.gui.block_editor` |
| R-UX-53 | `hds.gui.lookup`, `hds.gui.strings` |
| R-UX-54 | `hds.gui.lookup`, `hds.gui.block_editor` |
| R-UX-55 | `hds.gui.edit_dialogs`, `hds.gui.block_editor`, `hds.gui.main_window` |
| R-UX-56 | `hds.gui.edit_dialogs`, `hds.gui.main_window` |
| R-UX-57 | `hds.gui.edit_dialogs`, `hds.gui.main_window` |
| R-UX-60 | `hds.gui.go_to`, `hds.gui.dialog_commands`, `hds.gui.window_actions` |
| R-UX-61 | `hds.gui.go_to`, `hds.gui.dialog_commands`, `hds.gui.window_actions` |
| R-UX-62 | `hds.gui.go_to`, `hds.gui.dialog_commands`, `hds.gui.window_actions` |
| R-UX-63 | `hds.gui.go_to`, `hds.gui.dialog_commands`, `hds.gui.window_actions` |
| R-UX-64 | `hds.gui.go_to`, `hds.gui.dialog_commands`, `hds.gui.window_actions` |
| R-UX-65 | `hds.gui.go_to`, `hds.gui.dialog_commands`, `hds.gui.window_actions` |
| R-HF-14 | `src/hds/tool_import`, `hds.gui.tool_import_gui`, `hds.gui.strings` |
| R-HF-15 | `hds.gui.main_window` |
| R-HF-16 | `src/hds/tool_import`, `src/hds/cli`, `hds.gui.tool_import_gui` |
| R-HF-17 | `hds.example_copy` |
| R-HF-18 | `hds.gui.lookup`, `hds.gui.edit_dialogs`, `hds.drc.context`, `hds.signal_names` |
| R-HF-19 | `hds.signal_names`, `src/hds/config`, `hds.drc.electrical`, `hds.block_harness`, `hds.gui.block_editor` |
| R-HF-08 | `hds.gui.main_window`, `hds.gui.wires_table` |
| R-HF-09 | `hds.gui.main_window` |
| R-HF-10 | `src/hds/yaml_writer`, `hds.gui.main_window` |
| R-HF-11 | `hds.gui.device_window`, `src/hds/library` |
| R-HF-12 | `hds.gui.device_window`, `src/hds/library` |
| R-HF-13 | `hds.gui.requirements_dialog`, `hds.project_rename`, `src/hds/yaml_writer` |
| R-HF-01 | `src/hds/library`, `hds.gui.block_editor` |
| R-HF-02 | `src/hds/library` |
| R-HF-03 | `hds.gui.block_editor`, `hds.gui.strings` |
| R-HF-04 | `hds.project_rename`, `hds.gui.block_editor` |
| R-HF-05 | `hds.gui.block_editor`, `src/hds/block_edit` |
| R-HF-06 | `hds.project_rename`, `hds.gui.block_editor` |
| R-HF-07 | `hds.project_rename`, `hds.gui.block_editor`, `src/hds/block_edit` |
| R-BLD-29 | `.github/workflows/ci.yml`, `tests/gui/conftest.py` |
| R-BLD-30 | `hds.gui.inspector` |
| R-FLD-01 | `src/hds/vocabulary` |
| R-FLD-02 | `src/hds/blocks` |
| R-FLD-03 | `src/hds/blocks` |
| R-FLD-04 | `src/hds/blocks` |
| R-FLD-05 | `src/hds/block_outputs` |
| R-FLD-06 | `hds.schema`, `src/hds/vocabulary` |
| R-FLD-07 | `hds.project_report`, `hds.block_changes` |
| R-FLD-08 | `hds.types_edit` |
| R-FLD-09 | `src/hds/cli` |
| R-FLD-10 | `hds.gui.block_fields`, `hds.gui.block_editor` |
| R-FLD-11 | `hds.gui.block_fields`, `hds.gui.types_dialog` |
| R-FLD-12 | `src/hds/examples/flatsat/system.blocks.yaml`, `hds.gui.lookup` |
| R-FLD-13 | `src/hds/vocabulary`, `src/hds/cli` |
| R-FLD-14 | `src/hds/blocks` |
| R-FLD-15 | `src/hds/blocks`, `src/hds/block_outputs` |
| R-FLD-16 | `src/hds/block_outputs` |
| R-FLD-17 | `hds.project_report` |
| R-FLD-18 | `hds.gui.block_properties` |
| R-FLD-19 | `hds.gui.block_fields` |
| R-FLD-20 | `src/hds/examples/flatsat/config/types.json`, `src/hds/examples/flatsat/system.blocks.yaml` |
| R-TST-01 | `hds.ods.results`, `hds.project_status` |
| R-TST-02 | `hds.ods.results`, `hds.odf_read` |
| R-TST-03 | `hds.ods.results` |
| R-TST-04 | `hds.ods.results`, `hds.project_status` |
| R-TST-05 | `hds.ods.results` |
| R-TST-06 | `hds.gui.block_editor` |
| R-TST-07 | `hds.config.base` |
| R-TST-08 | `hds.ods.results` |
| R-TST-09 | `hds.ods.results` |
| R-TST-10 | `hds.project_status` |
| R-TST-11 | `hds.project_report` |
| R-TST-12 | `hds.gui.block_editor_base` |
| R-MATE-01 | `hds.mate_sheet`, `hds.interfaces` |
| R-MATE-02 | `hds.mate_sheet` |
| R-MATE-03 | `hds.mate_sheet` |
| R-MATE-04 | `hds.mate_sheet` |
| R-MATE-05 | `src/hds/cli`, `hds.mate_sheet` |
| R-MATE-06 | `src/hds/cli` |
| R-MATE-07 | `hds.mate_sheet`, `hds.connection_list` |
| R-MATE-08 | `hds.mate_sheet` |
| R-MATE-09 | `hds.interfaces`, `src/hds/cli` |
| R-MATE-10 | `hds.project_report` |
| R-MATE-11 | `hds.mate_sheet` |
| R-MATE-12 | `hds.mate_sheet` |
| R-MATE-13 | `hds.mate_sheet` |
| R-MATE-14 | `hds.mate_sheet` |
| R-MATE-15 | `hds.mate_sheet`, `src/hds/cli` |
| R-MATE-16 | `hds.mate_sheet`, `hds.interfaces`, `hds.project_report` |
| R-PERF-03 | `src/hds/blocks`, `hds.block_verify` |
| R-PERF-04 | `hds.project_status`, `hds.ods.results`, `.github/workflows/ci.yml` |
| R-PERF-05 | `hds.block_verify`, `hds.interfaces`, `hds.connection_list` |
| R-PERF-06 | `hds.project_rename` |
| R-PERF-07 | `hds.gui.block_editor`, `hds.gui.system_tab`, `hds.gui.lookup` |
| R-PERF-08 | `hds.drc.diagram_rules`, `hds.connection_list`, `hds.gui.block_editor`, `hds.odf_read`, `src/hds/meta`, `src/hds/blocks` |
| R-HF-40 | `hds.block_tie`, `src/hds/cli` |
| R-HF-41 | `hds.block_tie` |
| R-HF-42 | `hds.block_tie` |
| R-HF-43 | `hds.gui.block_editor`, `hds.gui.dialogs`, `hds.gui.strings` |
| R-HF-44 | `hds.gui.file_commands` |
| R-HF-45 | `src/hds/library`, `src/hds/cli`, `hds.gui.device_window` |
| R-HF-80 | `hds.drc.diagram_rules`, `hds.block_verify`, `hds.gui.strings` |
| R-HF-81 | `hds.block_verify` |
| R-HF-82 | `hds.mate_sheet`, `hds.connection_list`, `hds.cli.wires_commands` |
| R-VIEW-01 | `hds.gui.block_highlight`, `hds.gui.block_editor_actions`, `hds.gui.block_editor_base`, `hds.gui.block_canvas` |
| R-VIEW-02 | `hds.gui.block_highlight`, `hds.gui.block_editor_actions`, `hds.gui.block_editor_base` |
| R-VIEW-03 | `hds.gui.block_highlight` |
| R-VIEW-04 | `hds.gui.block_highlight`, `hds.gui.block_harness_commands` |
| R-VIEW-05 | `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-VIEW-06 | `hds.gui.block_canvas`, `hds.gui.block_editor` |
| R-VIEW-07 | `hds.gui.block_editor_base`, `hds.gui.block_editor_actions` |
| R-VIEW-08 | `hds.gui.block_canvas` |
| R-HF-34 | `hds.gui.requirements_dialog`, `hds.gui.strings` |
| R-HF-35 | `hds.gui.dialog_commands`, `hds.gui.commands`, `hds.gui.strings` |
| R-HF-36 | `hds.gui.device_window`, `hds.gui.strings` |
| R-HF-20 | `src/hds/cli`, `hds.ods.results` |
| R-HF-21 | `hds.export`, `src/hds/cli`, `hds.gui.dialogs`, `hds.gui.strings`, `hds.ods.results` |
| R-HF-22 | `hds.ods.results`, `hds.project_status`, `hds.project_report`, `hds.gui.block_editor_base` |
| R-HF-23 | `hds.ods.results` |
| R-HF-24 | `hds.ods.results` |
| R-HF-25 | `hds.ods.results`, `hds.project_status`, `hds.gui.block_editor_base`, `hds.odf_read` |
| R-HF-31 | `src/hds/tool_import`, `src/hds/cli` |
| R-HF-32 | `hds.gui.file_commands` |
| R-HF-33 | `hds.project_rename`, `hds.drc.electrical`, `hds.drc.diagram_rules`, `hds.signal_names`, `hds.gui.carry_dialog`, `hds.gui.file_commands`, `hds.gui.commands` |
| R-HF-37 | `hds.gui.block_fields`, `hds.gui.block_properties` |
| R-HF-38 | `hds.types_edit`, `hds.gui.block_fields`, `src/hds/cli` |
| R-HF-39 | `src/hds/block_outputs`, `hds.block_ports`, `src/hds/cli`, `hds.gui.block_file_commands`, `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-HF-26 | `hds.drc.library_rules`, `src/hds/library`, `src/hds/cli`, `hds.gui.library_window` |
| R-HF-27 | `hds.gui.library_window`, `src/hds/cli` |
| R-HF-28 | `hds.gui.file_commands` |
| R-HF-29 | `hds.yaml_writer.document`, `hds.yaml_writer.wires`, `hds.gui.edit_commands` |
| R-HF-30 | `hds.gui.lookup`, `hds.gui.edit_dialogs`, `hds.gui.block_editor_base` |
| R-HF-76 | `hds.gui.block_editor_base`, `hds.gui.system_tab`, `hds.gui.block_canvas_commands`, `hds.gui.project_commands` |
| R-HF-77 | `hds.gui.edit_commands`, `hds.gui.block_editor_actions` |
| R-HF-78 | `src/hds/block_edit`, `hds.gui.block_canvas_commands`, `hds.gui.block_harness_commands` |
| R-HF-79 | `hds.gui.block_fields`, `hds.gui.block_properties`, `hds.gui.block_multi`, `hds.gui.block_canvas_commands`, `hds.gui.block_editor_base` |
| R-FOLD-01 | `src/hds/blocks`, `hds.schema`, `hds.block_changes` |
| R-FOLD-02 | `src/hds/block_outputs` |
| R-FOLD-03 | `src/hds/block_outputs` |
| R-FOLD-04 | `src/hds/block_outputs` |
| R-FOLD-05 | `src/hds/block_edit`, `src/hds/block_outputs` |
| R-FOLD-06 | `hds.gui.block_canvas_commands`, `hds.gui.block_editor_actions`, `hds.gui.block_properties` |
| R-FOLD-07 | `hds.gui.block_canvas`, `hds.gui.block_editor_base`, `src/hds/block_edit` |
| R-FOLD-08 | `src/hds/examples/flatsat/system.blocks.yaml` |
| R-PDF-01 | `src/hds/cli`, `src/hds/block_outputs` |
| R-PDF-02 | `src/hds/block_outputs` |
| R-PDF-03 | `src/hds/block_outputs`, `hds.git_show` |
| R-PDF-04 | `hds.git_show` |
| R-PDF-05 | `src/hds/block_outputs`, `src/hds/cli`, `hds.gui.block_editor_actions` |
| R-PDF-06 | `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-LIB-60 | `hds.gui.dialogs`, `hds.gui.dialog_commands`, `hds.gui.strings` |
| R-LIB-61 | `hds.gui.dialogs` |
| R-LIB-62 | `hds.gui.dialogs`, `src/hds/library` |
| R-LIB-63 | `hds.gui.dialogs`, `hds.gui.dialog_commands` |
| R-BLIST-01 | `hds.block_import`, `hds.odf_read`, `src/hds/cli`, `hds.gui.block_editor_actions` |
| R-BLIST-02 | `hds.block_import`, `src/hds/block_edit` |
| R-BLIST-03 | `hds.block_import` |
| R-BLIST-04 | `hds.block_import`, `hds.odf_read` |
| R-BLIST-05 | `hds.block_import` |
| R-BLIST-06 | `hds.block_import`, `hds.gui.import_list_dialog` |
| R-BLIST-07 | `hds.block_import` |
| R-BLIST-08 | `hds.gui.import_list_dialog`, `hds.gui.block_editor_actions` |
| R-BLIST-09 | `src/hds/cli` |
| R-BLIST-10 | `tools/flatsat_example.py`, `src/hds/examples/flatsat/inputs/blocks-list.csv` |
| R-NEWH-01 | `hds.block_harness`, `src/hds/cli` |
| R-NEWH-02 | `hds.block_harness`, `src/hds/cli` |
| R-NEWH-03 | `hds.block_harness` |
| R-NEWH-04 | `hds.block_harness` |
| R-NEWH-05 | `hds.gui.block_harness_commands`, `hds.gui.block_editor_actions` |
| R-NEWH-06 | `hds.gui.block_harness_commands` |
| R-LIB-70 | `hds.library_users` |
| R-LIB-71 | `hds.library_users` |
| R-LIB-72 | `hds.library_users` |
| R-LIB-73 | `hds.library_users` |
| R-LIB-74 | `src/hds/cli`, `hds.library_users` |
| R-LIB-75 | `src/hds/cli`, `hds.library_users` |
| R-LIB-76 | `hds.gui.library_window`, `hds.gui.library_users`, `hds.gui.strings` |
| R-LIB-77 | `hds.gui.library_users`, `hds.gui.library_window` |
| R-LINE-01 | `src/hds/vocabulary`, `hds.schema` |
| R-LINE-02 | `hds.signal_names` |
| R-LINE-03 | `hds.block_verify` |
| R-LINE-04 | `hds.block_verify` |
| R-LINE-05 | `hds.block_verify` |
| R-LINE-06 | `hds.project_status`, `hds.block_verify`, `src/hds/cli` |
| R-LINE-07 | `src/hds/cli` |
| R-LINE-08 | `hds.gui.types_dialog`, `hds.gui.strings` |
| R-LINE-09 | `hds.gui.block_properties`, `hds.gui.strings` |
| R-LINE-10 | `src/hds/examples/flatsat/config/types.json` |
| R-LINE-11 | `hds.block_outputs.routes` |
| R-LINE-12 | `hds.block_outputs.routes` |
| R-LINE-13 | `hds.block_outputs.routes` |
| R-LINE-14 | `hds.block_outputs.routes` |
| R-LINE-15 | `hds.block_outputs.routes` |
| R-LINE-16 | `hds.block_outputs.routes` |
| R-LINE-17 | `hds.block_outputs.routes` |
| R-LINE-18 | `hds.block_outputs.routes` |
| R-LINE-19 | `hds.block_outputs.routes` |
| R-AIT-20 | `src/hds/tool_import`, `src/hds/cli` |
| R-AIT-21 | `src/hds/tool_import` |
| R-AIT-22 | `src/hds/tool_import` |
| R-AIT-23 | `src/hds/tool_import`, `src/hds/cli` |
| R-AIT-24 | `src/hds/cli`, `src/hds/tool_import` |
| R-AIT-25 | `src/hds/tool_import`, `src/hds/cli`, `hds.gui.tool_import_gui` |
| R-AIT-26 | `hds.gui.tool_import_gui`, `hds.gui.strings` |
| R-AIT-27 | `hds.gui.tool_import_gui`, `hds.gui.file_commands` |
| R-MULTI-01 | `hds.gui.block_multi`, `hds.gui.block_properties` |
| R-MULTI-02 | `hds.gui.block_multi`, `hds.gui.block_fields` |
| R-MULTI-03 | `src/hds/block_edit`, `hds.gui.block_canvas_commands` |
| R-MULTI-04 | `hds.gui.block_canvas_commands`, `hds.gui.strings` |
| R-MULTI-05 | `src/hds/block_edit`, `hds.gui.block_multi` |
| R-MULTI-06 | `src/hds/block_edit`, `hds.gui.block_multi` |
| R-MULTI-07 | `src/hds/block_edit`, `hds.gui.block_multi` |
| R-MULTI-08 | `hds.gui.block_multi` |
| R-FLD-30 | `src/hds/vocabulary`, `hds.schema` |
| R-FLD-31 | `src/hds/meta` |
| R-FLD-32 | `hds.types_edit`, `src/hds/vocabulary` |
| R-FLD-33 | `hds.project_status` |
| R-FLD-34 | `hds.project_report`, `hds.project_status` |
| R-FLD-35 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-FLD-36 | `hds.gui.inspector`, `hds.gui.harness_fields` |
| R-FLD-37 | `hds.gui.harness_fields`, `hds.gui.types_dialog`, `src/hds/examples/flatsat/config/types.json`, `tools/flatsat_example.py` |
| R-CHG-01 | `src/hds/meta`, `hds.schema` |
| R-CHG-02 | `hds.change_register`, `hds.config.labels`, `hds.config.value_checks` |
| R-CHG-03 | `src/hds/ods/layout53` |
| R-CHG-04 | `src/hds/ods/layout53`, `hds.config.base` |
| R-CHG-05 | `src/hds/ods/verify53` |
| R-CHG-06 | `hds.print_sheet`, `hds.harness_pdf` |
| R-CHG-07 | `hds.diff`, `hds.tool_import.reimport_merge` |
| R-CHG-08 | `hds.change_register`, `hds.gui.change_register_dialog` |
| R-CHG-09 | `hds.gui.change_register_dialog`, `hds.gui.dialog_commands`, `hds.gui.window_actions` |
| R-CHG-10 | `tools/flatsat_example.py`, `src/hds/examples/flatsat/W201.meta.yaml`, `src/hds/examples/flatsat/config/plan.json` |
| R-CHG-11 | `hds.cli.changes_commands` |
| R-CHG-12 | `hds.cli.changes_commands` |
| R-CHG-13 | `hds.change_register`, `hds.cli.changes_commands` |
| R-CHG-14 | `hds.yaml_writer.document`, `hds.change_register` |
| R-CHG-15 | `hds.change_register` |
| R-CHG-16 | `hds.cli.changes_commands` |
| R-CHG-17 | `hds.cli.changes_commands`, `hds.change_register` |
| R-CHG-18 | `hds.cli.changes_commands` |
| R-VISG-01 | `hds.gui.change_register_dialog` |
| R-VISG-02 | `hds.gui.change_register_dialog`, `hds.git_show`, `hds.gui.strings` |
| R-VISG-03 | `hds.gui.change_register_dialog`, `hds.gui.strings` |
| R-VISG-04 | `hds.gui.change_register_dialog` |
| R-VIEW-10 | `hds.gui.block_highlight`, `hds.gui.block_harness_commands`, `hds.gui.block_editor_actions`, `hds.git_show`, `hds.block_changes` |
| R-VIEW-11 | `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-VIEW-12 | `hds.gui.block_harness_commands` |
| R-VIEW-13 | `hds.gui.block_editor_base` |
| R-VIEW-14 | `src/hds/block_outputs`, `hds.block_changes`, `src/hds/cli` |
| R-VIEW-15 | `hds.gui.block_editor_actions`, `hds.gui.block_harness_commands` |
| R-VIEW-16 | `hds.block_highlight` |
| R-VIEW-17 | `src/hds/block_outputs`, `hds.block_highlight` |
| R-VIEW-18 | `hds.block_outputs.pdf_writer` |
| R-VIEW-19 | `hds.block_highlight`, `hds.gui.block_editor_base` |
| R-VIEW-20 | `hds.cli.blocks_commands` |
| R-VIEW-21 | `hds.cli.blocks_commands` |
| R-VIEW-22 | `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-VIEW-23 | `hds.gui.block_editor_actions` |
| R-VISC-08 | `hds.gui.dialogs` |
| R-VISC-09 | `hds.gui.types_dialog` |
| R-VISC-10 | `hds.gui.types_dialog` |
| R-VISC-13 | `hds.gui.block_multi` |
| R-VISC-14 | `src/hds/block_outputs` |
| R-VISC-15 | `hds.gui.block_canvas` |
| R-VISC-17 | `hds.gui.strings` |
| R-VISC-18 | `hds.gui.harness_fields` |
| R-VISC-19 | `hds.gui.library_users` |
| R-VISC-20 | `hds.gui.block_dialogs` |
| R-VISC-21 | `hds.gui.harness_fields` |
| R-VISC-22 | `hds.gui.harness_fields`, `hds.gui.inspector` |
| R-HF-64 | `src/hds/library`, `hds.drc.context`, `hds.gui.dialogs` |
| R-HF-65 | `hds.library_users`, `hds.gui.library_users`, `hds.gui.file_commands` |
| R-HF-66 | `src/hds/cli`, `src/hds/tool_import` |
| R-HF-88 | `src/hds/blocks`, `hds.block_harness`, `hds.gui.block_harness_commands`, `hds.gui.file_commands`, `hds.gui.start_card` |
| R-HF-89 | `hds.block_changes`, `hds.block_outputs.picture`, `hds.cli.blocks_commands`, `hds.gui.block_harness_commands` |
| R-HF-67 | `hds.gui.block_fields`, `hds.gui.block_multi` |
| R-HF-68 | `src/hds/block_edit`, `hds.gui.block_multi`, `hds.gui.block_properties`, `hds.gui.block_canvas_commands` |
| R-HF-69 | `hds.gui.strings`, `hds.gui.window_actions`, `hds.gui.main_window`, `hds.gui.block_editor_base` |
| R-HF-58 | `hds.gui.block_properties`, `hds.gui.system_tab`, `hds.gui.project_commands`, `hds.gui.main_window` |
| R-HF-59 | `hds.gui.device_window`, `hds.gui.project_commands`, `hds.gui.main_window` |
| R-HF-60 | `src/hds/blocks`, `src/hds/block_outputs` |
| R-HF-61 | `src/hds/block_outputs`, `hds.gui.block_highlight`, `hds.gui.block_canvas` |
| R-HF-62 | `src/hds/block_outputs` |
| R-HF-63 | `hds.signal_names`, `hds.block_verify`, `hds.gui.block_properties` |
| R-HF-70 | `hds.gui.export_dialog` |
| R-HF-71 | `hds.gui.export_dialog` |
| R-HF-72 | `hds.gui.export_dialog` |
| R-HF-84 | `hds.cli.base`, `hds.cli.harness_commands` |
| R-HF-85 | `hds.gui.project_export_dialog`, `hds.cli.harness_commands` |
| R-HF-50 | `hds.mate_sheet`, `hds.interfaces`, `hds.project_report`, `src/hds/cli`, `hds.gui.dialogs` |
| R-HF-51 | `hds.mate_sheet`, `hds.project_report`, `src/hds/cli` |
| R-HF-56 | `hds.gui.block_canvas_commands`, `hds.gui.strings` |
| R-HF-57 | `hds.gui.block_canvas_commands`, `hds.gui.strings` |
| R-HF-52 | `hds.block_import` |
| R-HF-53 | `hds.block_import` |
| R-HF-54 | `hds.block_import`, `hds.block_verify`, `src/hds/cli`, `hds.gui.block_editor_actions` |
| R-HF-55 | `hds.block_import`, `src/hds/cli` |
| R-HF-73 | `hds.block_verify`, `hds.trace`, `hds.block_ports`, `hds.gui.block_editor_base` |
| R-HF-74 | `hds.project_status`, `hds.project_export` |
| R-HF-75 | `hds.ods.results` |
| R-VISB-01 | `hds.gui.import_list_dialog` |
| R-VISB-02 | `hds.gui.block_harness_commands` |
| R-VISB-03 | `hds.gui.block_editor_base` |
| R-VISB-04 | `hds.gui.block_editor`, `hds.gui.block_editor_base` |
| R-VISB-05 | `hds.gui.block_editor_actions` |
| R-VISB-06 | `hds.gui.block_harness_commands` |
| R-VISB-07 | `hds.gui.import_list_dialog` |
| R-VISB-11 | `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-VISB-12 | `hds.gui.theme.qss` |
| R-VISB-16 | `hds.gui.strings`, `hds.gui.block_harness_commands` |
| R-HELP-01 | `hds.manual`, `hds.gui.manual_window`, `hds.gui.dialog_commands`, `hds.gui.window_actions`, `hds.gui.main_window` |
| R-HELP-02 | `pyproject.toml`, `tools/components.py`, `REUSE.toml`, `hds.manual` |
| R-HELP-03 | `hds.gui.dialog_commands`, `hds.gui.manual_window` |
| R-HELP-04 | `hds.gui.manual_window`, `hds.gui.window_actions` |
| R-HELP-05 | `hds.manual`, `hds.gui.manual_window` |
| R-HELP-06 | `hds.manual`, `hds.gui.manual_window` |
| R-HELP-07 | `hds.manual`, `hds.gui.manual_window` |
| R-HELP-08 | `docs/QUICK_START.md`, `hds.gui.manual_window` |
| R-HOME-10 | `hds.gui.start_card` |
| R-HOME-11 | `hds.gui.start_card`, `hds.gui.dialog_commands`, `hds.gui.main_window` |
| R-HOME-12 | `hds.gui.start_card` |
| R-BLD-31 | `tests/gui/conftest.py` |
| R-BLD-32 | `tests/gui/conftest.py` |
| R-BLD-33 | `tests/gui/conftest.py`, `hds.gui.main_window` |
| R-BOXC-01 | `hds.block_verify`, `hds.drc.diagram_rules` |
| R-BOXC-02 | `hds.drc.diagram_rules` |
| R-BOXC-03 | `hds.drc.diagram_rules` |
| R-BOXC-04 | `hds.drc.diagram_rules`, `hds.drc` |
| R-BOXC-05 | `hds.project_status`, `hds.drc.diagram_rules` |
| R-BOXC-06 | `hds.block_verify`, `hds.drc.diagram_rules` |
| R-BOXC-07 | `hds.vocabulary.base`, `hds.drc.diagram_rules` |
| R-BOXC-08 | `hds.vocabulary.reading`, `hds.vocabulary.writing` |
| R-BOXC-09 | `hds.vocabulary.edits`, `hds.types_edit` |
| R-BOXC-10 | `hds.cli.types_commands` |
| R-BOXC-11 | `hds.gui.types_dialog` |
| R-BOXC-12 | `hds.drc.diagram_rules` |
| R-DOC-20 | `docs/images`, `docs/GETTING_STARTED.md`, `README.md` |
| R-DOC-21 | `docs/GETTING_STARTED.md` |
| R-DOC-22 | `docs/GETTING_STARTED.md`, `docs/QUICK_START.md`, `README.md` |
| R-DOC-23 | `docs/GETTING_STARTED.md`, `hds.project_report` |
| R-DOC-24 | `.github/SECURITY.md` |
| R-DOC-25 | `hds.gui.start_card` |
| R-DOC-40 | `docs/images`, `docs/GETTING_STARTED.md` |
| R-DOC-41 | `README.md` |
| R-DOC-42 | `docs/GETTING_STARTED.md` |
| R-DOC-43 | `docs/BLOCKS_FORMAT.md` |
| R-DOC-44 | `docs/QUICK_START.md` |
| R-DOC-45 | `README.md`, `docs/QUICK_START.md`, `docs/GETTING_STARTED.md` |
| R-PEXP-01 | `hds.project_export`, `hds.cli.harness_commands` |
| R-PEXP-02 | `hds.project_export` |
| R-PEXP-03 | `hds.project_export`, `hds.cli.harness_commands` |
| R-PEXP-04 | `hds.project_export`, `hds.export` |
| R-PEXP-05 | `hds.project_export`, `hds.cli.harness_commands` |
| R-PEXP-06 | `hds.gui.project_export_dialog`, `hds.gui.dialog_commands`, `hds.gui.window_actions`, `hds.gui.strings` |
| R-PEXP-07 | `hds.gui.project_export_dialog`, `hds.gui.strings`, `hds.gui.pdf_option` |
| R-PEXP-08 | `hds.gui.project_export_dialog`, `hds.gui.strings` |
| R-PEXP-09 | `hds.gui.project_export_dialog`, `hds.gui.strings` |
| R-PEXP-10 | `hds.gui.project_export_dialog`, `hds.gui.strings`, `hds.project_export` |
| R-PDF-10 | `hds.harness_pdf`, `hds.export` |
| R-PDF-11 | `hds.export`, `hds.harness_pdf` |
| R-PDF-12 | `hds.harness_pdf` |
| R-PDF-13 | `hds.harness_pdf`, `hds.cli.harness_commands` |
| R-PDF-14 | `hds.harness_pdf`, `tools/flatsat_example.py` |
| R-PDF-15 | `hds.harness_pdf`, `hds.block_outputs.pdf_writer` |
| R-PDF-16 | `hds.cli.harness_commands`, `hds.project_export`, `hds.export` |
| R-PDF-17 | `hds.gui.pdf_option`, `hds.gui.export_dialog`, `hds.gui.project_export_dialog` |
| R-PASTE-01 | `src/hds/block_edit`, `hds.gui.block_canvas_commands` |
| R-PASTE-02 | `src/hds/block_edit`, `hds.gui.block_canvas_commands`, `hds.gui.strings` |
| R-PASTE-03 | `src/hds/block_edit`, `hds.gui.block_canvas_commands` |
| R-PASTE-04 | `src/hds/block_edit`, `hds.gui.block_canvas_commands` |
| R-CLBL-01 | `src/hds/config` |
| R-CLBL-02 | `src/hds/config`, `src/hds/ods/plan` |
| R-CLBL-03 | `src/hds/config`, `src/hds/ods/plan` |
| R-CLBL-04 | `src/hds/config`, `src/hds/ods/plan` |
| R-CLBL-05 | `src/hds/ods/plan`, `src/hds/ods/verify`, `src/hds/ods/verify53` |
| R-CLBL-06 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-CLBL-07 | `hds.gui.harness_canvas`, `hds.gui.file_commands` |
| R-CLBL-08 | `hds.gui.config_dialog` |
| R-CLBL-09 | `src/hds/examples/flatsat/config/plan.json`, `src/hds/examples/flatsat/config/kinds/Bench/plan.json`, `docs/example_coverage.csv` |
| R-CLBL-10 | `hds.ods.plan.labels_list`, `hds.export` |
| R-CLBL-11 | `hds.ods.plan.part_sheets`, `hds.ods.plan.labels_list` |
| R-CLBL-12 | `hds.export`, `hds.provenance` |
| R-CLBL-13 | `hds.ods.plan.labels_list`, `hds.export` |
| R-CLBL-14 | `hds.export` |
| R-CLBL-15 | `hds.cli.harness_commands`, `hds.project_export`, `docs/example_coverage.csv` |
| R-CLBL-16 | `hds.gui.pdf_option`, `hds.gui.export_dialog`, `hds.gui.project_export_dialog` |
| R-CLBL-17 | `hds.ods.plan.labels_list`, `hds.ods.plan.part_sheets` |
| R-CLBL-18 | `hds.project_export`, `hds.gui.project_export_dialog` |
| R-CLBL-19 | `hds.provenance`, `hds.project_status` |
| R-CLBL-20 | `hds.export` |
| R-CLBL-21 | `hds.ods.plan.labels_list` |
| R-CLBL-22 | `hds.gui.strings`, `docs/CLI.md` |
| R-CLBL-23 | `hds.export`, `hds.provenance` |
| R-SJ-01 | `hds.yaml_writer.connectors`, `hds.yaml_writer.values` |
| R-SJ-02 | `hds.adapter`, `hds.drc.context`, `src/hds/ods/plan` |
| R-SJ-03 | `hds.yaml_writer.connectors` |
| R-SJ-04 | `hds.yaml_writer.connectors` |
| R-SJ-05 | `hds.yaml_writer.connectors` |
| R-SJ-06 | `hds.yaml_writer.connectors` |
| R-SJ-07 | `hds.yaml_writer.connectors` |
| R-SJ-08 | `hds.gui.edit_dialogs`, `hds.gui.edit_commands`, `hds.gui.strings` |
| R-SJ-09 | `hds.gui.harness_canvas`, `hds.gui.inspector`, `hds.gui.commands`, `tools/flatsat_example.py` |
| R-SJ-10 | `hds.drc.workmanship_rules`, `hds.workmanship`, `hds.pigtail` |
| R-TPL-01 | `src/hds/ods/layout53` |
| R-TPL-02 | `src/hds/ods/layout53` |
| R-TPL-03 | `src/hds/ods/layout53` |
| R-TPL-04 | `src/hds/ods/layout53` |
| R-TPL-05 | `src/hds/ods/layout53` |
| R-TPL-06 | `src/hds/ods/layout53` |
| R-TPL-07 | `src/hds/meta`, `hds.gui.strings`, `tools/flatsat_example.py` |
| R-TPL-08 | `src/hds/config`, `src/hds/ods/layout53` |
| R-TPL-09 | `src/hds/ods/layout53` |
| R-TPL-10 | `src/hds/ods/verify53` |
| R-TPL-11 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPL-12 | `docs/example_coverage.csv`, `src/hds/examples/flatsat` |
| R-TPLFIX-30 | `src/hds/meta`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPLFIX-31 | `src/hds/meta`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPLFIX-32 | `hds.gui.inspector`, `hds.gui.strings` |
| R-TPLFIX-33 | `src/hds/config`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPLFIX-34 | `src/hds/config`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPLFIX-35 | `src/hds/config`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPLFIX-36 | `src/hds/ods/layout53` |
| R-TPLFIX-37 | `src/hds/config`, `hds.drc.parts`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-TPLFIX-38 | `src/hds/ods/verify53` |
| R-TPLFIX-39 | `tools/flatsat_example.py` |
| R-RATE-01 | `src/hds/config` |
| R-RATE-02 | `src/hds/config` |
| R-RATE-03 | `hds.drc.rules` |
| R-RATE-04 | `hds.drc.rules` |
| R-RATE-05 | `hds.drc.rules` |
| R-RATE-06 | `hds.drc.rules` |
| R-RATE-07 | `src/hds/config`, `hds.gui.config_dialog` |
| R-RATE-08 | `hds.gui.config_dialog` |
| R-RATE-09 | `tools/flatsat_example.py` |
| R-KEY-01 | `src/hds/block_edit`, `hds.gui.block_canvas`, `hds.gui.block_canvas_commands`, `hds.gui.strings` |
| R-KEY-02 | `hds.gui.block_canvas_commands`, `hds.gui.block_file_commands`, `hds.gui.block_editor` |
| R-KEY-03 | `src/hds/block_edit` |
| R-KEY-04 | `hds.gui.block_canvas`, `hds.gui.block_canvas_commands` |
| R-KEY-05 | `src/hds/block_edit`, `hds.gui.block_canvas`, `hds.gui.block_editor_actions`, `hds.gui.block_editor_base` |
| R-KEY-06 | `hds.gui.block_canvas`, `hds.gui.block_editor` |
| R-KEY-07 | `hds.gui.block_canvas_commands`, `hds.gui.block_editor_base`, `hds.gui.block_editor_actions`, `hds.gui.block_canvas`, `hds.gui.strings` |
| R-KEY-08 | `hds.gui.block_editor_actions` |
| R-TRACE-10 | `hds.trace`, `hds.block_verify` |
| R-TRACE-11 | `hds.trace` |
| R-TRACE-12 | `hds.trace` |
| R-TRACE-13 | `hds.trace`, `hds.ods.results` |
| R-TRACE-14 | `hds.trace`, `src/hds/cli` |
| R-TRACE-15 | `hds.project_report`, `hds.trace` |
| R-WKM-01 | `src/hds/config` |
| R-WKM-02 | `src/hds/config`, `hds.drc.release`, `hds.provenance` |
| R-WKM-03 | `src/hds/config` |
| R-WKM-04 | `src/hds/config`, `src/hds/cli` |
| R-WKM-05 | `src/hds/config`, `hds.gui.config_dialog` |
| R-WKM-06 | `hds.drc.workmanship_rules` |
| R-WKM-07 | `hds.drc.workmanship_rules` |
| R-WKM-08 | `hds.drc.workmanship_rules` |
| R-WKM-09 | `src/hds/ods/plan`, `hds.workmanship` |
| R-WKM-10 | `src/hds/ods/plan` |
| R-WKM-11 | `src/hds/ods/verify` |
| R-WKM-12 | `tools/flatsat_example.py`, `src/hds/examples/flatsat/config/workmanship.json` |
| R-PIG-01 | `src/hds/vocabulary` |
| R-PIG-02 | `src/hds/vocabulary`, `hds.types_edit` |
| R-PIG-03 | `src/hds/meta`, `hds.pigtail` |
| R-PIG-04 | `hds.pigtail`, `hds.wires_io`, `hds.cli.wires_commands` |
| R-PIG-05 | `hds.drc.review_rules` |
| R-PIG-06 | `hds.drc.review_rules` |
| R-PIG-07 | `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-PIG-08 | `hds.types_edit`, `hds.cli.types_commands` |
| R-PIG-09 | `hds.gui.inspector`, `hds.gui.commands`, `hds.gui.harness_canvas`, `hds.gui.wires_table`, `hds.gui.types_dialog` |
| R-TPLFIX-60 | `src/hds/meta`, `tools/flatsat_example.py` |
| R-TPLFIX-61 | `hds.drc.review_rules` |
| R-TPLFIX-62 | `hds.pigtail`, `hds.gui.commands`, `hds.gui.inspector`, `hds.gui.strings` |
| R-TPLFIX-63 | `src/hds/ods/layout53` |
| R-TPLFIX-64 | `src/hds/ods/verify53`, `src/hds/ods/verify` |
| R-TPLFIX-65 | `hds.pigtail`, `src/hds/ods/layout53`, `src/hds/ods/verify53` |
| R-VISD-01 | `src/hds/block_edit`, `hds.gui.block_canvas_commands` |
| R-VISF-06 | `hds.overview_pdf` |
| R-VISF-31 | `hds.gui.pdf_option`, `hds.gui.export_dialog`, `hds.gui.strings` |
| R-VISF-07 | `hds.overview`, `hds.overview_pdf`, `hds.block_outputs.pdf_writer`, `hds.export`, `hds.project_export`, `hds.cli.harness_commands` |
| R-VISF-08 | `hds.overview` |
| R-VISF-16 | `hds.gui.overview_view`, `hds.gui.strings` |
| R-VISF-24 | `hds.overview` |
| R-VISF-28 | `hds.overview`, `hds.gui.overview_view` |
| R-A11Y-01 | `hds.gui.a11y`, `hds.gui.theme.style`, `hds.gui.wires_table`, `hds.gui.pin_matrix_tab`, `hds.gui.pin_table` |
| R-A11Y-02 | `hds.gui.theme.qss` |
| R-A11Y-03 | `hds.gui.block_canvas`, `hds.gui.a11y`, `hds.gui.window_base`, `hds.gui.dialogs`, `hds.gui.strings` |
| R-A11Y-04 | `hds.overview`, `hds.overview_pdf`, `hds.gui.theme.tokens` |
| R-A11Y-05 | `hds.gui.block_canvas`, `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-A11Y-06 | `hds.gui.overview_view`, `hds.gui.strings` |
| R-A11Y-07 | `hds.gui.pin_face_view`, `hds.gui.inspector`, `hds.gui.strings` |
| R-A11Y-08 | `hds.gui.pin_face_view`, `hds.gui.strings` |
| R-A11Y-09 | `hds.gui.dialogs` |
| R-A11Y-10 | `hds.gui.a11y`, `hds.gui.main_window`, `hds.gui.strings` |
| R-A11Y-11 | `hds.gui.strings` |
| R-A11Y-12 | `hds.gui.a11y`, `hds.gui.block_properties`, `hds.gui.block_fields`, `hds.gui.window_base` |
| R-A11Y-13 | `hds.gui.theme.style` |
| R-A11Y-14 | `hds.gui.block_fields`, `hds.gui.a11y` |
| R-A11Y-15 | `hds.gui.block_canvas` |
| R-A11Y-17 | `hds.gui.theme.palette` |
| R-A11Y-18 | `hds.gui.types_dialog`, `hds.gui.theme.vision` |
| R-A11Y-19 | `hds.gui.check_dialog`, `hds.gui.strings` |
| R-A11Y-20 | `hds.gui.dialogs` |
| R-VISG-40 | `hds.gui.types_dialog` |
| R-VISG-41 | `hds.gui.export_dialog`, `hds.export`, `hds.gui.strings` |
| R-VISG-42 | `hds.gui.theme.qss` |
| R-VISG-43 | `hds.gui.types_dialog`, `hds.gui.dialogs`, `hds.gui.change_register_dialog` |
| R-VISG-44 | `hds.gui.pdf_option`, `hds.gui.export_dialog`, `hds.gui.project_export_dialog`, `hds.gui.strings` |
| R-VISG-45 | `hds.gui.export_dialog`, `hds.gui.pdf_option`, `hds.export`, `hds.gui.strings` |
| R-VISG-46 | `hds.gui.harness_canvas_sync` |
| R-VISG-47 | `hds.gui.project_export_dialog`, `hds.gui.strings` |
| R-VISG-48 | `hds.gui.theme.qss` |
| R-VISD-22 | `src/hds/block_edit`, `hds.gui.block_canvas_commands` |
| R-VISD-06 | `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-VISD-07 | `hds.gui.block_canvas`, `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-VISD-08 | `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-VISD-10 | `hds.gui.block_canvas` |
| R-VISD-03 | `hds.gui.project_export_dialog` |
| R-VISD-04 | `hds.gui.project_export_dialog` |
| R-VISD-05 | `hds.project_export`, `hds.gui.project_export_dialog`, `hds.gui.strings` |
| R-VISF-14 | `hds.gui.config_dialog`, `hds.gui.strings` |
| R-VISF-15 | `hds.gui.pin_table`, `hds.gui.strings` |
| R-VISF-19 | `hds.gui.types_dialog`, `hds.gui.strings` |
| R-VISF-20 | `hds.gui.config_dialog` |
| R-VISF-21 | `hds.gui.check_dialog` |
| R-VISF-22 | `hds.part_replace`, `hds.gui.library_users`, `hds.gui.strings` |
| R-VISF-23 | `hds.gui.edit_commands`, `hds.gui.strings` |
| R-VISF-27 | `hds.gui.project_parts_dialog` |
| R-VISF-29 | `hds.gui.config_dialog`, `hds.gui.strings` |
| R-VISF-30 | `src/hds/ods/layout53`, `src/hds/ods/verify53`, `hds.ods.verify.checking` |
| R-VISF-32 | `hds.gui.theme.qss` |
| R-VISD-17 | `hds.gui.project_export_dialog`, `hds.gui.strings` |
| R-VISD-16 | `hds.gui.strings`, `hds.gui.block_canvas_commands`, `hds.gui.block_editor_base`, `hds.gui.project_export_dialog` |
| R-VISE-09 | `hds.ods.table`, `hds.ods.fit`, `hds.ods.odf` |
| R-VISE-02 | `hds.gui.start_card` |
| R-VISE-11 | `hds.gui.theme.qss` |
| R-VISE-12 | `hds.gui.command_search`, `hds.gui.strings` |
| R-VISE-13 | `hds.gui.go_to`, `hds.gui.dialog_commands` |
| R-VISE-14 | `hds.gui.start_card` |
| R-VISE-15 | `hds.gui.start_card`, `hds.gui.strings` |
| R-VISE-18 | `hds.gui.manual_window` |
| R-VISF-01 | `hds.print_sheet`, `hds.harness_pdf`, `hds.export`, `hds.project_export`, `hds.gui.pdf_option` |
| R-VISF-04 | `hds.harness_pdf` |
| R-VISG-20 | `hds.harness_pdf`, `hds.print_sheet` |
| R-VISG-21 | `hds.harness_pdf`, `hds.print_sheet`, `docs/CLI.md` |
| R-VISG-22 | `hds.harness_pdf`, `docs/CLI.md` |
| R-VISG-23 | `hds.cli.harness_commands`, `docs/CLI.md` |
| R-VISF-05 | `hds.harness_pdf` |
| R-VISF-25 | `hds.harness_pdf` |
| R-VISE-19 | `hds.gui.manual_window`, `hds.gui.strings` |
| R-VISE-20 | `hds.gui.manual_window` |
| R-VISE-21 | `hds.gui.check_dialog` |
| R-VISE-23 | `hds.gui.window_base` |
| R-VISE-24 | `hds.gui.config_dialog`, `hds.gui.strings` |
| R-VISE-26 | `hds.gui.check_dialog` |
| R-VISF-02 | `src/hds/ods/layout53`, `hds.ods.odf`, `src/hds/ods/verify53` |
| R-VISG-10 | `hds.ods.layout53.cover_notes`, `hds.ods.layout53.base`, `hds.ods.verify53.cover_notes` |
| R-VISG-11 | `hds.ods.layout53.base`, `hds.ods.layout53.harness_sheet`, `hds.ods.verify53.harness_rows` |
| R-VISG-12 | `hds.ods.layout53.cover_notes`, `hds.ods.verify53.cover_notes` |
| R-VISF-11 | `src/hds/ods/layout53`, `hds.ods.fit`, `src/hds/ods/plan` |
| R-VISF-12 | `src/hds/ods/layout53`, `src/hds/ods/plan`, `hds.ods.fit`, `src/hds/ods/verify53` |
| R-VISF-13 | `src/hds/ods/plan`, `hds.ods.fit` |
| R-VISF-17 | `src/hds/ods/layout53` |
| R-PERF-09 | `tests/test_performance.py` |
| R-BLK-96 | `hds.gui.block_file_commands`, `hds.gui.block_editor`, `hds.gui.block_editor_base` |
| R-HF-86 | `hds.gui.manual_window`, `hds.manual`, `hds.gui.dialog_commands`, `hds.gui.block_dialogs`, `hds.gui.block_harness_commands`, `hds.gui.block_fields`, `hds.gui.types_dialog`, `hds.gui.standards_dialog` |
| R-HF-87 | `hds.gui.go_to`, `hds.gui.dialog_commands`, `hds.gui.report_dialog`, `hds.gui.check_dialog`, `hds.gui.project_commands` |
| R-HF-83 | `hds.field_numbers`, `hds.block_import`, `hds.gui.block_fields` |
| R-PERF-10 | `hds.gui.harness_canvas` |
| R-PERF-11 | `hds.gui.commands` |
| R-VISF-03 | `hds.pin_face`, `hds.gui.pin_face_view`, `hds.gui.theme.tokens`, `hds.gui.strings` |
| R-VISF-09 | `hds.gui.theme.qss` |
| R-VISF-10 | `hds.gui.inspector` |
| R-VISF-26 | `hds.gui.pin_face_view`, `hds.gui.inspector`, `hds.gui.strings` |
| R-HF-90 | `src/hds/ods/plan`, `src/hds/ods/verify`, `src/hds/ods/layout53` |
| R-HF-91 | `hds.harness_pdf`, `hds.export`, `src/hds/ods/plan` |
| R-HF-92 | `hds.workmanship`, `src/hds/ods/plan`, `src/hds/ods/verify` |
| R-BLD-40 | `hds.gui.harness_canvas` |
| R-BLD-41 | `tests/test_windows_names.py` |
| R-BLD-42 | `tests/test_offline_audit.py` |
| R-HF-95 | `hds.export`, `hds.cli.harness_commands`, `hds.gui.export_dialog` |
| R-HF-96 | `hds.drc.print_rules`, `hds.drc`, `hds.drc.context`, `hds.print_sheet`, `hds.export` |
| R-HF-93 | `hds.drc.electrical` |
| R-HF-94 | `hds.drc.electrical` |
| R-BLD-43 | `hds.file_names`, `hds.files` |
| R-BLD-44 | `hds.gui.file_commands`, `hds.library.reading`, `hds.block_harness`, `src/hds/vocabulary`, `hds.standards`, `hds.gui.device_window` |
| R-HF-99 | `hds.gui.pin_table` |
| R-HFF-01 | `hds.gui.edit_commands`, `hds.gui.dialog_commands`, `hds.gui.manual_window` |
| R-HFF-02 | `hds.gui.edit_dialogs` |
| R-HF-97 | `hds.block_verify`, `hds.trace`, `hds.gui.block_editor_base`, `hds.block_ports` |
| R-HF-98 | `hds.cli.blocks_commands` |
| R-HFF-05 | `hds.part_replace`, `hds.cli.parts_commands` |
| R-HFF-06 | `hds.drc.parts`, `hds.cli.config_commands` |
| R-HFF-03 | `hds.gui.block_properties`, `hds.gui.block_fields`, `hds.gui.block_multi` |
| R-HFF-04 | `hds.block_import`, `hds.gui.import_list_dialog`, `hds.gui.block_editor_actions`, `hds.cli.blocks_commands` |
| R-HKEY-01 | `hds.gui.harness_canvas`, `hds.gui.strings` |
| R-HKEY-02 | `hds.gui.harness_canvas`, `hds.gui.commands`, `hds.gui.edit_commands` |
| R-HKEY-03 | `hds.gui.harness_canvas`, `hds.gui.harness_arrange`, `hds.gui.window_actions` |
| R-HKEY-04 | `hds.gui.harness_canvas`, `hds.gui.main_window`, `hds.gui.edit_commands` |
| R-HKEY-05 | `hds.gui.harness_canvas`, `hds.gui.inspector`, `hds.gui.window_actions` |
| R-HKEY-06 | `hds.gui.harness_canvas`, `hds.gui.harness_canvas_items`, `hds.gui.window_actions` |
| R-HKEY-07 | `hds.gui.harness_canvas`, `hds.gui.harness_canvas_base`, `hds.gui.strings` |
| R-HKEY-08 | `hds.gui.window_actions`, `hds.gui.strings` |
| R-HFF-08 | `hds.gui.dialogs`, `hds.gui.manual_window` |
| R-HFF-09 | `hds.gui.file_commands`, `hds.gui.dialog_commands` |
| R-HFF-11 | `hds.gui.types_dialog`, `hds.gui.project_parts_dialog`, `hds.gui.dialogs`, `hds.gui.project_commands` |
| R-HFF-10 | `hds.gui.config_dialog`, `hds.gui.project_commands`, `src/hds/vocabulary`, `hds.gui.types_dialog` |
| R-HFF-07 | `hds.config.edits`, `hds.cli.config_commands`, `hds.gui.config_dialog` |
| R-A11Y-21 | `hds.gui.theme.manager`, `docs/GETTING_STARTED.md` |
| R-A11Y-30 | `hds.gui.block_canvas` |
| R-A11Y-31 | `hds.gui.harness_canvas_base` |
| R-A11Y-32 | `hds.gui.a11y`, `hds.gui.theme.style` |
| R-A11Y-33 | `hds.gui.a11y`, `hds.gui.add_connector_dialog` |
| R-A11Y-34 | `hds.gui.overview_view` |
| R-A11Y-35 | `hds.gui.command_search` |
| R-A11Y-36 | `hds.gui.strings` |
| R-A11Y-37 | `hds.gui.a11y`, `hds.gui.block_canvas`, `hds.gui.harness_canvas_base` |
| R-A11Y-38 | `hds.gui.strings` |
| R-A11Y-39 | `hds.gui.strings` |
| R-A11Y-40 | `hds.gui.main_window`, `hds.gui.system_tab`, `hds.gui.block_properties`, `hds.gui.strings` |
| R-A11Y-41 | `hds.gui.pin_matrix_tab` |
| R-A11Y-42 | `hds.gui.inspector` |
| R-BLD-50 | `hds.drc.context`, `hds.drc.review_rules`, `hds.drc.rules` |
| R-BLD-51 | `tests/gui/test_harness_keys_gui.py` |
| R-HFF-23 | `hds.provenance`, `hds.export`, `hds.ods.plan.workbook`, `hds.ods.verify.other_sheets`, `hds.gui.export_dialog` |
| R-HFF-24 | `hds.export`, `hds.provenance`, `hds.ods.results`, `hds.ods.plan.net_sheets`, `hds.ods.verify.other_sheets`, `hds.cli.harness_commands`, `hds.gui.export_dialog` |
| R-HFF-25 | `hds.ods.plan.workbook`, `hds.ods.verify.other_sheets`, `hds.export`, `hds.gui.export_dialog` |
| R-HFF-26 | `hds.ods.layout53.base`, `hds.ods.verify53.base`, `hds.project_status` |
| R-HFF-31 | `hds.gui.carry_dialog`, `hds.gui.block_canvas_commands`, `hds.gui.block_port_commands`, `hds.gui.file_commands`, `hds.gui.requirements_dialog` |
| R-HFF-32 | `hds.gui.block_canvas`, `hds.gui.block_editor_actions`, `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-HFF-33 | `hds.gui.block_editor_actions`, `hds.gui.system_tab`, `hds.gui.block_editor` |
| R-HFF-27 | `hds.part_replace`, `hds.gui.project_parts_dialog`, `hds.gui.strings` |
| R-HFF-28 | `hds.drc.rules` |
| R-HFF-34 | `hds.trace` |
| R-HFF-35 | `hds.block_changes`, `hds.block_outputs.base`, `hds.block_outputs.picture`, `hds.cli.blocks_commands`, `hds.block_import` |
| R-HFF-36 | `hds.block_outputs.pdf_writer`, `hds.project_export`, `hds.cli.harness_commands` |
| R-HFF-20 | `hds.gui.change_register_dialog`, `hds.gui.strings` |
| R-HFF-21 | `hds.change_register`, `hds.cli.changes_commands`, `hds.gui.change_register_dialog`, `hds.gui.dialog_commands` |
| R-HFF-22 | `hds.gui.change_register_dialog`, `hds.change_register`, `hds.gui.manual_window` |
| R-HFF-39 | `docs/GETTING_STARTED.md` |
| R-HFF-37 | `hds.gui.menu_search`, `hds.gui.theme.style` |
| R-HFF-38 | `hds.gui.window_base`, `hds.gui.window_actions`, `hds.gui.preview_pane`, `hds.gui.a11y`, `hds.gui.project_export_dialog`, `hds.gui.main_window` |
| R-HFF-29 | `hds.gui.project_commands`, `hds.gui.dialog_commands`, `hds.gui.types_dialog` |
| R-HFF-30 | `hds.gui.edit_commands`, `hds.gui.window_actions`, `hds.gui.inspector`, `hds.gui.strings` |
| R-BLD-52 | `tests/gui/test_a11y_keyboard_focus.py` |
| R-BLD-53 | `tests/gui/test_hf4_typed_work_gui.py` |
| R-BLD-54 | `tests/gui/conftest.py` |
| R-BLD-55 | `pyproject.toml`, `.github/workflows/ci.yml` |
| R-BLD-56 | `tests/gui/conftest.py` |
| R-BLD-57 | `tests/gui/test_a11ywin_gui.py` |
| R-BLD-58 | `hds.gui.menu_search` |
| R-BLD-59 | `.github/workflows/ci.yml`, `tests/dot_diag.py` |
| R-VISG-70 | `hds.gui.project_export_dialog` |
| R-VISG-71 | `hds.gui.project_export_dialog` |
| R-VISH-30 | `hds.gui.dialogs`, `hds.gui.strings` |
| R-VISH-31 | `hds.gui.types_dialog` |
| R-VISH-32 | `hds.gui.types_dialog` |
| R-VISH-33 | `hds.gui.strings` |
| R-VISH-34 | `hds.gui.change_register_dialog`, `hds.gui.strings` |
| R-VISG-72 | `hds.project_export` |
| R-VISG-97 | `hds.gui.metadata`, `hds.gui.inspector_base` |
| R-VISG-98 | `hds.gui.metadata`, `hds.gui.inspector_fields` |
| R-VISG-99 | `hds.gui.inspector_sections`, `hds.gui.metadata` |
| R-VISG-73 | `hds.gui.project_export_dialog` |
| R-VISG-74 | `hds.gui.export_dialog` |
| R-VISH-10 | `hds.gui.block_multi` |
| R-VISH-11 | `hds.gui.block_editor_actions` |
| R-VISH-12 | `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-VISH-13 | `hds.gui.block_editor`, `hds.gui.block_editor_base` |
| R-VISG-93 | `hds.gui.types_dialog` |
| R-VISG-94 | `hds.gui.change_register_dialog`, `hds.gui.strings` |
| R-VISG-95 | `hds.gui.change_register_dialog` |
| R-VISG-65 | `hds.gui.theme.qss` |
| R-VISG-66 | `hds.gui.block_canvas`, `hds.gui.strings` |
| R-VISH-40 | `hds.block_outputs.base`, `hds.block_outputs.picture` |
| R-VISH-41 | `hds.block_outputs.labels` |
| R-VISH-42 | `hds.block_outputs.labels` |
| R-VISG-67 | `hds.gui.block_canvas` |
| R-VISG-84 | `hds.ods.table` |
| R-VISH-01 | `hds.gui.harness_canvas_sync`, `hds.gui.harness_canvas_base` |
| R-VISH-02 | `hds.gui.harness_canvas`, `hds.gui.harness_canvas_sync` |
| R-VISG-85 | `hds.ods.layout53.base` |
| R-VISG-86 | `hds.ods.table`, `hds.ods.odf` |
| R-VISG-87 | `hds.ods.table`, `hds.ods.odf` |
| R-VISG-88 | `hds.project_status` |
| R-VISH-50 | `hds.overview_pdf`, `hds.overview` |
| R-VISH-51 | `hds.overview` |
| R-VISH-52 | `hds.overview` |
| R-VISG-60 | `hds.gui.manual_window` |
| R-VISG-90 | `hds.overview`, `hds.overview_pdf` |
| R-VISG-91 | `hds.gui.overview_view`, `hds.gui.strings` |
| R-VISG-92 | `hds.overview_pdf` |
| R-VISG-61 | `hds.gui.manual_window` |
| R-VISH-20 | `hds.gui.new_device_dialog`, `hds.gui.cell_table` |
| R-VISH-21 | `hds.gui.device_window_base` |
| R-VISH-22 | `hds.gui.device_window`, `hds.gui.device_window_base` |
| R-VISG-62 | `hds.gui.manual_window` |
| R-VISG-78 | `hds.print_sheet`, `hds.harness_pdf` |
| R-VISG-79 | `hds.print_sheet`, `hds.harness_pdf` |
| R-VISG-80 | `hds.harness_pdf` |
| R-VISG-81 | `hds.harness_pdf`, `hds.print_sheet` |
| R-VISH-60 | `hds.ods.table`, `hds.ods.odf` |
| R-VISH-61 | `hds.ods.table` |
| R-VISG-82 | `hds.harness_pdf` |
| R-HFF-42 | `src/hds/meta`, `hds.change_register`, `hds.provenance` |
| R-HFF-43 | `hds.cli.changes_commands`, `hds.change_register` |
| R-HFF-44 | `hds.cli.changes_commands`, `hds.change_register` |
| R-HFF-45 | `hds.gui.config_dialog` |
| R-HFF-46 | `hds.gui.pin_table`, `hds.gui.cell_table`, `hds.gui.strings` |
| R-VISG-50 | `hds.project_status` |
| R-VISG-51 | `hds.overview` |
| R-VISG-52 | `hds.overview_pdf` |
| R-VISG-53 | `hds.overview_pdf`, `hds.overview` |
| R-HFF-40 | `hds.gui.file_commands`, `hds.gui.commands`, `hds.gui.strings` |
| R-HFF-41 | `hds.gui.file_commands`, `hds.gui.commands`, `hds.gui.strings` |
| R-HFF-50 | `hds.gui.menu_search`, `hds.gui.strings` |
| R-HFF-56 | `hds.gui.block_canvas`, `hds.gui.block_editor_actions`, `hds.gui.block_port_commands`, `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-HFF-57 | `hds.block_changes`, `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-HFF-47 | `docs/GETTING_STARTED.md`, `tools/usability_kit.py` |
| R-HFF-48 | `tools/usability_kit.py` |
| R-HFF-49 | `tools/usability_kit.py` |
| R-HFF-51 | `hds.gui.change_register_dialog`, `hds.gui.strings` |
| R-HFF-52 | `hds.gui.dialogs`, `hds.cli.changes_commands` |
| R-HFF-55 | `hds.gui.edit_commands`, `hds.gui.dialog_commands`, `hds.gui.harness_canvas_sync`, `hds.gui.strings` |
| R-HFF-53 | `hds.ods.carry`, `hds.ods.results`, `hds.ods.plan.workbook`, `hds.ods.verify.checking`, `hds.export`, `hds.project_export`, `hds.cli.harness_commands`, `hds.gui.export_dialog`, `hds.gui.strings` |
| R-HFF-54 | `hds.ods.results`, `hds.export`, `hds.project_status`, `hds.project_export`, `hds.cli.harness_commands` |
| R-HFF-60 | `hds.gui.inspector_base`, `hds.gui.inspector`, `hds.gui.strings` |
| R-HFF-61 | `hds.gui.lookup`, `hds.gui.strings`, `tools/usability_kit.py` |
| R-HFF-59 | `hds.yaml_writer.values`, `hds.yaml_writer.connectors`, `hds.yaml_writer.document`, `hds.library.writing`, `src/hds/vocabulary`, `hds.cli.types_commands` |
| R-HFF-58 | `hds.gui.project_export_dialog`, `hds.project_export`, `hds.gui.strings` |
| R-DOC-50 | `docs/images`, `docs/GETTING_STARTED.md` |
| R-DOC-51 | `README.md` |
| R-DOC-52 | `docs/GETTING_STARTED.md` |
| R-DOC-53 | `docs/QUICK_START.md` |
| R-DOC-54 | `docs/GETTING_STARTED.md`, `README.md` |
| R-DOC-55 | `docs/BLOCKS_FORMAT.md` |
| R-DOC-60 | `docs/images`, `docs/GETTING_STARTED.md` |
| R-DOC-61 | `README.md` |
| R-DOC-62 | `docs/QUICK_START.md` |
| R-DOC-63 | `docs/GETTING_STARTED.md`, `docs/BLOCKS_FORMAT.md` |
| R-DOC-64 | `docs/BLOCKS_FORMAT.md` |
| R-DOC-65 | `README.md` |
| R-DOC-70 | `docs/images`, `docs/GETTING_STARTED.md` |
| R-DOC-71 | `README.md` |
| R-DOC-72 | `docs/QUICK_START.md` |
| R-DOC-73 | `docs/GETTING_STARTED.md` |
| R-DOC-74 | `docs/CLI.md` |
| R-DOC-75 | `docs/BLOCKS_FORMAT.md` |
| R-A11Y-49 | `hds.gui.inspector_widgets`, `hds.gui.cell_table` |
| R-HFF-62 | `hds.gui.add_connector_dialog`, `hds.gui.edit_dialogs`, `hds.gui.dialog_commands`, `hds.gui.edit_commands` |
| R-HFF-63 | `hds.export`, `hds.project_export`, `hds.gui.export_dialog`, `hds.gui.strings` |
| R-HFF-84 | `hds.gui.a11y`, `hds.gui.theme.style`, `hds.gui.block_properties`, `hds.gui.strings` |
| R-HFF-85 | `hds.gui.edit_dialogs`, `hds.gui.strings` |
| R-HFF-86 | `hds.gui.inspector_base`, `hds.gui.file_commands`, `hds.gui.strings` |
| R-HFF-87 | `hds.gui.add_connector_dialog`, `hds.gui.edit_dialogs` |
| R-HFF-88 | `hds.gui.file_commands` |
| R-HFF-89 | `hds.gui.inspector_widgets` |
| R-HFF-90 | `hds.overview`, `hds.overview_pdf` |
| R-HFF-91 | `hds.overview_pdf` |
| R-HFF-92 | `src/hds/meta` |
| R-HFF-93 | `hds.gui.inspector_base`, `hds.gui.main_window` |
| R-HFF-94 | `hds.gui.main_window` |
| R-HFF-95 | `hds.gui.a11y` |
| R-HFF-70 | `hds.drc.diagram_rules`, `hds.block_verify`, `hds.types_edit` |
| R-HFF-71 | `hds.drc.rules`, `hds.part_replace`, `hds.cli.parts_commands`, `hds.gui.project_parts_dialog`, `hds.gui.strings` |
| R-HFF-72 | `hds.types_edit` |
| R-HFF-73 | `hds.types_edit` |
| R-HFF-74 | `hds.vocabulary.reading` |
| R-HFF-76 | `hds.git_show`, `hds.block_outputs.pdf_writer`, `hds.block_outputs.base`, `hds.block_highlight`, `hds.cli.blocks_commands`, `hds.gui.block_editor_actions` |
| R-HFF-77 | `hds.block_highlight`, `hds.cli.blocks_commands`, `hds.gui.block_editor_base` |
| R-HFF-78 | `hds.block_highlight`, `hds.cli.blocks_commands`, `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-HFF-79 | `hds.block_highlight`, `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-HFF-80 | `hds.gui.strings`, `docs/GETTING_STARTED.md` |
| R-HFF-81 | `hds.block_outputs.base`, `hds.block_outputs.picture`, `hds.block_highlight`, `hds.gui.block_editor_base` |
| R-HFF-82 | `hds.block_highlight`, `hds.cli.blocks_commands`, `hds.gui.block_editor_actions` |
| R-HFF-83 | `hds.block_highlight`, `hds.gui.block_editor_base` |
| R-DOCF-01 | `src/hds/meta` |
| R-DOCF-02 | `hds.config.base`, `hds.config.loading`, `hds.config.value_checks`, `hds.drc` |
| R-DOCF-03 | `hds.cli.blocks_commands`, `hds.block_highlight`, `hds.gui.block_editor_actions` |
| R-DOCF-04 | `src/hds/meta`, `hds.yaml_writer.connectors`, `hds.tool_import.reimport_merge`, `hds.library.device_data` |
| R-DOCF-05 | `hds.adapter`, `hds.drc.review_rules` |
| R-DOCF-06 | `src/hds/meta` |
| R-DOCF-07 | `hds.cli.harness_commands`, `hds.cli.blocks_commands`, `hds.cli.types_commands`, `hds.types_edit` |
| R-DOCF-08 | `hds.reqs` |
| R-DOCF-09 | `hds.gui.wires_table` |
| R-DOCF-10 | `hds.gui.strings`, `hds.gui.block_editor_base` |
| R-DOCF-11 | `hds.block_harness`, `hds.gui.file_commands` |
| R-DOCF-20 | `hds.gui.window_actions`, `hds.gui.block_editor_actions` |
| R-DOCF-21 | `hds.gui.check_dialog`, `hds.gui.strings`, `src/hds/drc` |
| R-DOCF-22 | `hds.config.base`, `hds.print_sheet`, `hds.gui.pdf_option` |
| R-DOCF-23 | `src/hds/cli` |
| R-DOCF-24 | `hds.cli.blocks_commands` |
| R-DOCF-25 | `hds.gui.types_dialog`, `hds.gui.strings` |
| R-DOCF-26 | `hds.gui.strings`, `hds.block_verify` |
| R-DOCF-27 | `hds.gui.project_export_dialog`, `hds.files`, `hds.library.writing`, `hds.gui.wires_table`, `hds.gui.block_properties`, `hds.gui.go_to`, `hds.gui.block_file_commands` |
| R-DOCF-28 | `hds.gui.start_card`, `tools/build_installer.py`, `hds.gui.block_properties` |
| R-DOCF-40 | `hds.schema` |
| R-DOCF-41 | `hds.ods.plan.workbook` |
| R-DOCF-42 | `hds.project_status` |
| R-DOCF-43 | `src/hds/examples/flatsat/inputs/OBC-board.net` |
| R-DOCF-44 | `hds.cli.blocks_commands` |
| R-DOCF-45 | `hds.blocks.problems` |
| R-DOCF-46 | `docs/META_FORMAT.md`, `docs/BLOCKS_FORMAT.md` |
| R-DOCF-47 | `hds.gui.strings` |
| R-DOCF-48 | `src/hds/meta` |
| R-DOCF-49 | `src/hds/meta`, `hds.config.base` |
| R-DOCF-50 | `src/hds/examples/flatsat` |
| R-DOCF-51 | `src/hds/examples/system.blocks.yaml` |
| R-DOCF-52 | `pyproject.toml` |
| R-DOCF-53 | `src/hds/drc` |
| R-LIB-78 | `src/hds/library`, `hds.drc.library_rules` |
| R-LIB-79 | `src/hds/meta`, `hds.schema` |
| R-LIB-80 | `hds.drc.library_rules`, `hds.library.reading` |
| R-LIB-81 | `hds.library.writing` |
| R-LIB-82 | `hds.library.writing` |
| R-LIB-83 | `hds.cli.library_commands` |
| R-LIB-84 | `hds.gui.library_window`, `hds.gui.strings` |
| R-LIB-85 | `hds.gui.library_window`, `tools/flatsat_example.py` |
| R-PERF-12 | `tests/test_performance.py`, `tests/runner_speed.py` |
| R-A11Y-50 | `hds.gui.edit_dialogs`, `hds.gui.command_search`, `hds.gui.dialog_commands`, `hds.gui.lookup`, `hds.gui.strings` |
| R-A11Y-51 | `hds.gui.block_properties`, `hds.gui.a11y` |
| R-A11Y-52 | `hds.gui.a11y`, `hds.gui.types_dialog`, `hds.gui.block_fields`, `hds.gui.harness_fields`, `hds.gui.standards_dialog`, `hds.gui.block_harness_commands`, `hds.gui.project_export_dialog`, `hds.gui.project_parts_dialog` |
| R-A11Y-53 | `hds.gui.a11y`, `hds.gui.window_base`, `hds.gui.file_commands`, `hds.gui.export_dialog`, `hds.gui.report_dialog`, `hds.gui.project_export_dialog`, `hds.gui.add_connector_dialog`, `hds.gui.edit_dialogs` |
| R-A11Y-54 | `hds.gui.pin_face_view` |
| R-A11Y-55 | `hds.gui.edit_dialogs`, `hds.gui.dialogs` |
| R-A11Y-56 | `hds.gui.block_canvas_base`, `hds.gui.block_canvas_view`, `hds.gui.harness_canvas_base`, `hds.gui.harness_canvas` |
| R-A11Y-57 | `hds.gui.export_dialog`, `hds.gui.report_dialog` |
| R-A11Y-58 | `hds.gui.project_export_dialog` |
| R-A11Y-59 | `hds.gui.new_device_dialog` |
| R-A11Y-60 | `hds.gui.types_dialog`, `hds.gui.strings` |
| R-A11Y-61 | `hds.gui.lookup`, `hds.gui.harness_canvas_base`, `hds.gui.strings` |
| R-A11Y-62 | `hds.gui.cell_table`, `hds.gui.inspector_sections`, `hds.gui.strings` |
| R-A11Y-63 | `hds.gui.strings` |
| R-A11Y-64 | `hds.gui.a11y` |
| R-A11Y-65 | `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-FREE-01 | `hds.free_pins` |
| R-FREE-02 | `hds.free_pins` |
| R-FREE-03 | `hds.free_pins` |
| R-FREE-04 | `hds.free_pins`, `hds.mate_sheet` |
| R-FREE-05 | `hds.free_pins` |
| R-FREE-06 | `hds.free_pins`, `hds.interfaces`, `hds.project_report`, `src/hds/cli` |
| R-FREE-07 | `hds.free_pins`, `hds.interfaces`, `hds.schema` |
| R-FREE-08 | `hds.gui.block_properties`, `hds.gui.block_editor_base` |
| R-NET-01 | `hds.device_pins` |
| R-NET-02 | `hds.device_pins` |
| R-NET-03 | `hds.device_pins` |
| R-NET-04 | `hds.device_pins` |
| R-NET-05 | `hds.gui.device_pins_window`, `hds.gui.block_port_commands`, `hds.gui.block_properties`, `hds.gui.block_editor_actions` |
| R-NET-06 | `hds.gui.device_pins_window` |
| R-NET-07 | `hds.gui.device_pins_window`, `hds.gui.dialog_commands`, `hds.gui.system_tab` |
| R-NET-08 | `hds.gui.go_to`, `hds.gui.dialog_commands` |
| R-VIEW-24 | `hds.block_highlight`, `hds.block_verify` |
| R-VIEW-25 | `hds.block_highlight`, `hds.cli.blocks_commands` |
| R-VIEW-26 | `hds.block_highlight` |
| R-VIEW-27 | `hds.cli.blocks_commands` |
| R-VIEW-28 | `hds.cli.blocks_commands` |
| R-VIEW-29 | `hds.gui.block_editor_actions`, `hds.gui.block_editor_base`, `hds.gui.strings` |
| R-A11Y-70 | `hds.gui.a11y`, `hds.gui.block_canvas_base`, `hds.gui.harness_canvas` |
| R-A11Y-71 | `hds.gui.pin_face_view` |
| R-A11Y-72 | `hds.gui.strings`, `hds.gui.a11y`, `hds.gui.edit_dialogs`, `hds.gui.library_window`, `hds.gui.device_window`, `hds.gui.project_export_dialog`, `hds.gui.config_dialog`, `hds.gui.export_dialog` |
| R-A11Y-73 | `hds.gui.preview_pane` |
| R-A11Y-74 | `hds.gui.main_window` |
| R-FILL-01 | `hds.open_values`, `hds.ods.plan.workbook` |
| R-FILL-02 | `hds.open_values` |
| R-FILL-03 | `hds.open_values` |
| R-FILL-04 | `hds.open_values` |
| R-FILL-05 | `hds.open_values` |
| R-FILL-06 | `hds.cli.harness_commands`, `hds.open_values` |
| R-FILL-07 | `hds.project_report` |
| R-FILL-08 | `hds.gui.fill_count`, `hds.gui.block_file_commands` |
| R-GAPF-07 | `hds.open_values`, `hds.gui.block_file_commands` |
| R-GAPF-08 | `hds.open_values` |
| R-GAPF-09 | `hds.open_values` |
| R-GAPF-10 | `hds.gui.fill_count`, `hds.gui.block_file_commands` |
| R-GAPF-01 | `hds.gui.device_pins_window` |
| R-GAPF-02 | `hds.free_pins`, `hds.device_pins`, `hds.gui.block_properties`, `hds.schema` |
| R-GAPF-03 | `hds.free_pins`, `hds.device_pins`, `hds.gui.block_properties` |
| R-GAPF-04 | `hds.gui.block_properties`, `hds.gui.block_port_commands` |
| R-GAPF-05 | `hds.gui.block_properties` |
| R-GAPF-06 | `hds.gui.block_properties` |
| R-GAPF-11 | `hds.files`, `hds.yaml_writer.document` |
| R-GAPF-12 | `hds.files`, `hds.cli.blocks_commands`, `hds.project_rename` |
| R-GAPF-13 | `hds.blocks.files`, `hds.gui.block_file_commands`, `hds.types_edit` |
| R-GAPF-14 | `hds.gui.file_commands` |
| R-GAPF-15 | `hds.files`, `hds.export` |
| R-GAPF-16 | `hds.yaml_writer.document` |
| R-GAPF-17 | `hds.gui.dialog_commands`, `hds.gui.check_dialog` |
| R-GAPF-18 | `hds.drc.rules` |
| R-GAPF-19 | `hds.library_users`, `hds.gui.new_device_dialog`, `hds.gui.strings` |
| R-GAPF-20 | `hds.ods.plan.base`, `hds.ods.plan.wire_rows`, `hds.ods.plan.part_sheets`, `hds.ods.verify.reading` |
| R-GAPF-21 | `hds.ods.fit`, `hds.ods.plan.base`, `hds.ods.layout53.base` |
| R-GAPF-22 | `hds.project_export` |
| R-GAPF-23 | `hds.export` |
| R-GAPF-24 | `hds.gui.dialogs`, `hds.gui.window_actions`, `hds.gui.window_base` |
| R-GAPF-25 | `hds.standards` |
| R-GAPF-26 | `hds.wires_io`, `hds.cli.wires_commands` |
| R-GAPF-27 | `hds.gui.block_harness_commands`, `hds.gui.strings` |
| R-GAPF-28 | `hds.gui.commands`, `hds.gui.file_commands`, `hds.gui.main_window` |
| R-GAPF-29 | `hds.gui.block_editor`, `hds.gui.block_editor_base` |
| R-GAPF-30 | `hds.gui.export_dialog`, `hds.gui.strings` |
| R-YAML-01 | `hds.yaml_words` |
| R-YAML-02 | `hds.yaml_words`, `hds.meta.base`, `hds.blocks.base`, `hds.cli.blocks_commands` |
| R-YAML-03 | `hds.drc.review_rules`, `hds.adapter`, `hds.config.base` |
| R-YAML-04 | `hds.adapter` |
| R-YAML-05 | `hds.yaml_words`, `hds.library.reading`, `hds.cli.library_commands`, `hds.gui.library_window` |
| R-YAML-06 | `hds.gui.commands`, `hds.gui.file_commands` |
| R-YAML-07 | `hds.gui.file_commands`, `hds.gui.commands`, `hds.gui.dialogs` |
| R-YAML-08 | `hds.gui.yaml_words_note` |
| R-A11Y-80 | `hds.gui.a11y`, `hds.gui.pin_face_view`, `hds.gui.preview_pane`, `hds.gui.main_window` |
| R-A11Y-81 | `hds.gui.strings`, `hds.gui.report_dialog` |
| R-A11Y-82 | `hds.gui.config_dialog` |
| R-A11Y-83 | `hds.gui.pin_face_view`, `hds.gui.strings` |
| R-RETEST-01 | `hds.ods.retest` |
| R-RETEST-02 | `hds.ods.retest` |
| R-RETEST-03 | `hds.ods.retest` |
| R-RETEST-04 | `hds.ods.retest` |
| R-RETEST-05 | `hds.cli.harness_commands` |
| R-RETEST-06 | `hds.ods.results`, `hds.cli.harness_commands` |
| R-RETEST-07 | `hds.gui.retest_dialog` |
| R-RETEST-08 | `hds.gui.export_dialog` |
| R-RETEST-09 | `hds.ods.retest` |
| R-RETEST-10 | `hds.ods.retest` |
| R-RETEST-11 | `hds.cli.harness_commands` |
| R-RETEST-12 | `hds.ods.retest`, `hds.cli.harness_commands` |
| R-RETEST-13 | `hds.ods.retest`, `hds.cli.harness_commands` |
| R-RETEST-14 | `hds.cli.harness_commands` |
| R-RETEST-15 | `hds.project_report` |
| R-RETEST-16 | `hds.ods.retest` |
| R-SIG-06 | `hds.signal_rows` |
| R-SIG-07 | `hds.signal_rows` |
| R-SIG-08 | `hds.signal_rows` |
| R-SIG-09 | `hds.cli.wires_commands`, `hds.signal_rows` |
| R-SIG-10 | `hds.cli.wires_commands` |
| R-SIG-11 | `hds.gui.go_to`, `hds.device_pins` |
| R-SIG-12 | `hds.gui.go_to`, `hds.gui.dialog_commands` |
| R-NET-09 | `hds.device_pins` |
| R-NET-10 | `hds.device_pins`, `hds.ods.table` |
| R-NET-11 | `hds.cli.wires_commands` |
| R-NET-12 | `hds.cli.wires_commands` |
| R-NET-13 | `hds.gui.device_pins_window` |
| R-NET-14 | `hds.gui.device_pins_window` |
| R-PRJDIFF-01 | `hds.project_diff`, `hds.diff`, `hds.git_show` |
| R-PRJDIFF-02 | `hds.project_diff` |
| R-PRJDIFF-03 | `hds.project_diff`, `hds.block_changes` |
| R-PRJDIFF-04 | `hds.project_diff`, `hds.change_register` |
| R-PRJDIFF-05 | `hds.project_diff`, `src/hds/cli` |
| R-PRJDIFF-06 | `hds.project_diff`, `src/hds/cli` |
| R-PRJDIFF-07 | `hds.cli.harness_commands`, `hds.project_diff` |
| R-PRJDIFF-08 | `hds.gui.project_diff_dialog`, `hds.gui.window_actions` |
| R-BOUND-01 | `hds.block_boundary` |
| R-BOUND-02 | `hds.block_boundary`, `hds.block_verify` |
| R-BOUND-03 | `hds.cli.blocks_commands`, `hds.block_boundary` |
| R-BOUND-04 | `hds.block_boundary`, `hds.cli.blocks_commands` |
| R-BOUND-05 | `hds.block_boundary`, `hds.block_outputs.lists`, `hds.project_report` |
| R-BOUND-06 | `hds.block_highlight` |
| R-BOUND-07 | `hds.cli.blocks_commands`, `hds.block_highlight` |
| R-BOUND-08 | `hds.gui.block_harness_commands`, `hds.gui.block_editor_actions`, `hds.gui.strings` |
| R-CHKF-15 | `hds.block_boundary`, `hds.project_report`, `hds.gui.block_editor_actions` |
| R-CHKF-16 | `hds.block_boundary`, `hds.block_verify`, `hds.connection_list`, `hds.cli.blocks_commands` |
| R-CHKF-17 | `hds.block_boundary` |
| R-CHKF-18 | `hds.block_outputs.picture`, `hds.block_highlight`, `hds.gui.block_canvas_base`, `hds.gui.block_editor_base` |
| R-CHKF-01 | `hds.yaml_words`, `hds.adapter` |
| R-CHKF-02 | `hds.yaml_words`, `hds.adapter`, `hds.cli.blocks_commands`, `hds.gui.commands` |
| R-CHKF-03 | `hds.yaml_words`, `hds.adapter` |
| R-CHKF-04 | `hds.yaml_words`, `hds.yaml_writer.document`, `hds.gui.commands`, `hds.gui.strings` |
| R-CHKF-05 | `hds.yaml_words`, `hds.gui.commands`, `hds.gui.strings` |
| R-CHKF-06 | `hds.ods.retest` |
| R-CHKF-08 | `hds.gui.go_to`, `hds.signal_rows`, `hds.cli.wires_commands` |
| R-CHKF-09 | `hds.cli.wires_commands` |
| R-CHKF-10 | `hds.device_pins`, `hds.cli.wires_commands`, `hds.gui.device_pins_window` |
| R-CHKF-11 | `hds.block_edit.merging`, `hds.gui.block_file_commands`, `hds.gui.strings` |
| R-CHKF-12 | `hds.cli.blocks_commands` |
| R-CHKF-13 | `hds.gui.system_tab`, `hds.gui.strings` |
| R-A11Y-84 | `hds.gui.retest_dialog`, `hds.gui.strings` |
| R-CHKF-14 | `hds.gui.device_pins_window`, `hds.device_pins`, `hds.gui.strings` |
| R-A11Y-85 | `hds.gui.go_to`, `hds.gui.dialog_commands`, `hds.gui.strings` |
| R-SIGREN-01 | `hds.signal_rename`, `hds.cli.signal_commands`, `hds.yaml_writer.wires` |
| R-SIGREN-02 | `hds.signal_rename` |
| R-SIGREN-03 | `hds.signal_rename` |
| R-SIGREN-04 | `hds.signal_rename` |
| R-SIGREN-05 | `hds.signal_rename` |
| R-SIGREN-06 | `hds.cli.signal_commands`, `hds.cli` |
| R-SIGREN-07 | `hds.gui.signal_rename_dialog`, `hds.gui.dialog_commands`, `hds.gui.window_actions`, `hds.gui.strings` |
| R-SIGREN-08 | `hds.gui.signal_rename_dialog`, `hds.signal_rename` |
| R-PARTUSE-01 | `hds.part_uses` |
| R-PARTUSE-02 | `hds.part_uses` |
| R-PARTUSE-03 | `hds.part_uses` |
| R-PARTUSE-04 | `hds.cli.parts_commands`, `hds.part_uses` |
| R-PARTUSE-05 | `hds.cli.parts_commands` |
| R-PARTUSE-06 | `hds.gui.go_to`, `hds.device_pins`, `hds.gui.strings` |
| R-PARTUSE-07 | `hds.gui.go_to`, `hds.gui.dialog_commands` |
| R-PERF-13 | `tests/project_generator.py`, `tests/test_performance.py`, `.github/workflows/ci.yml` |
| R-PERF-14 | `hds.open_values`, `hds.cli.harness_commands` |
| R-PERF-15 | `hds.project_report` |
| R-PERF-16 | `hds.ods.retest`, `hds.cli.harness_commands` |
| R-PERF-17 | `hds.project_diff`, `hds.cli.harness_commands` |
| R-PERF-18 | `hds.signal_rename`, `hds.cli.signal_commands` |
| R-PERF-19 | `hds.part_uses`, `hds.cli.parts_commands` |
| R-PERF-20 | `hds.block_boundary`, `hds.cli.blocks_commands` |
| R-PERF-21 | `hds.project_export`, `hds.cli.harness_commands` |
| R-PERF-22 | `hds.gui.fill_count`, `hds.open_values` |
| R-PERF-23 | `hds.gui.go_to`, `hds.device_pins` |
| R-PERF-24 | `hds.gui.go_to`, `hds.gui.command_search` |
| R-CHKG-03 | `hds.ods.retest`, `hds.ods.results`, `hds.gui.export_dialog`, `hds.gui.signal_rename_dialog` |
| R-CHKG-06 | `hds.ods.retest`, `hds.cli.harness_commands` |
| R-CHKG-07 | `hds.ods.retest`, `hds.cli.harness_commands` |
| R-CHKG-08 | `hds.project_diff` |
| R-CHKG-09 | `hds.project_diff`, `hds.interface_changes` |
| R-CHKG-10 | `hds.gui.project_diff_dialog`, `hds.gui.strings` |
| R-A11Y-91 | `hds.gui.project_diff_dialog`, `hds.gui.strings` |
| R-CHKG-01 | `hds.signal_rename`, `hds.cli.signal_commands`, `hds.gui.signal_rename_dialog`, `hds.gui.strings` |
| R-CHKG-02 | `hds.gui.signal_rename_dialog`, `hds.gui.file_commands`, `hds.gui.strings` |
| R-CHKG-04 | `hds.signal_rename`, `hds.cli.signal_commands`, `hds.gui.signal_rename_dialog` |
| R-CHKG-05 | `hds.signal_rename`, `hds.cli.signal_commands`, `hds.gui.signal_rename_dialog`, `hds.gui.strings` |
| R-CHKG-11 | `hds.part_uses` |
| R-CHKG-12 | `hds.part_uses` |
| R-CHKG-13 | `hds.gui.dialog_commands`, `hds.gui.go_to`, `hds.gui.strings` |
| R-A11Y-90 | `hds.gui.signal_rename_dialog`, `hds.gui.strings` |
| R-A11Y-92 | `hds.gui.signal_rename_dialog`, `hds.gui.strings` |
| R-DOC-80 | `docs/images`, `docs/GETTING_STARTED.md` |
| R-DOC-81 | `README.md`, `docs/QUICK_START.md` |
| R-DOC-82 | `docs/GETTING_STARTED.md` |
| R-DOC-83 | `docs/BLOCKS_FORMAT.md` |
| R-DOC-84 | `docs/CLI.md` |
| R-DOC-86 | `docs/images`, `docs/GETTING_STARTED.md` |
| R-DOC-87 | `README.md`, `docs/QUICK_START.md` |
| R-DOC-88 | `docs/GETTING_STARTED.md` |
| R-DOC-89 | `docs/GETTING_STARTED.md` |
| R-A11Y-93 | `hds.gui.project_diff_dialog` |
| R-PERF-25 | `hds.ods.plan.base`, `hds.ods.plan.workbook`, `hds.ods.layout53.cover_notes`, `hds.ods.layout53.harness_sheet` |
| R-PERF-26 | `hds.project_report`, `hds.project_status`, `hds.open_values`, `hds.adapter` |
| R-PERF-27 | `hds.project_report`, `hds.gui.report_dialog` |
| R-PERF-28 | `hds.git_show`, `hds.interface_changes`, `hds.project_diff`, `hds.diff` |
| R-PERF-29 | `hds.project_diff`, `hds.gui.project_diff_dialog` |
| R-PERF-30 | `hds.gui.fill_count`, `hds.gui.block_file_commands` |
| R-VISF-40 | `hds.gui.block_editor_head`, `hds.gui.block_editor_base`, `hds.ods.results` |
| R-VISF-41 | `hds.gui.block_file_commands`, `hds.gui.strings`, `hds.gui.block_editor_base` |
| R-VISF-43 | `hds.gui.block_canvas_items` |
| R-VISF-45 | `hds.gui.device_pins_window` |
| R-VISF-46 | `hds.gui.strings` |
| R-VISF-47 | `hds.gui.go_to` |
| R-VISF-48 | `hds.gui.a11y`, `hds.gui.device_pins_window`, `hds.gui.block_file_commands`, `hds.gui.block_editor` |
| R-VISF-50 | `hds.ods.retest` |
| R-VISF-51 | `hds.gui.retest_dialog` |
| R-VISF-52 | `hds.ods.retest` |
| R-VISF-53 | `hds.open_values` |
| R-VISF-54 | `hds.block_boundary` |
| R-VISF-55 | `hds.ods.table`, `hds.project_diff` |
| R-VISF-56 | `hds.project_diff` |
| R-VISF-57 | `hds.gui.yaml_words_note`, `hds.gui.strings`, `hds.gui.file_commands` |
| R-VISF-58 | `hds.gui.project_diff_dialog`, `hds.gui.strings` |
| R-UPG-01 | `hds.yaml_writer.values` |
| R-UPG-02 | `hds.yaml_writer.values` |
| R-UPG-03 | `hds.yaml_writer.connectors`, `hds.library.device_data` |
| R-WALK-01 | `hds.gui.start_card` |
| R-WALK-02 | `hds.block_edit.copies`, `hds.gui.block_canvas_commands` |
| R-WALK-03 | `hds.gui.block_canvas`, `hds.gui.block_canvas_view`, `hds.gui.block_canvas_commands` |
| R-WALK-04 | `hds.gui.block_multi` |
| R-WALK-05 | `hds.gui.library_offer`, `hds.gui.device_window`, `hds.gui.library_window`, `hds.gui.dialog_commands`, `hds.gui.dialogs` |
| R-WALK-06 | `hds.gui.block_properties` |
| R-WALK-07 | `hds.gui.config_dialog` |
| R-WALK-08 | `hds.gui.dialogs`, `hds.gui.config_dialog`, `hds.gui.check_dialog`, `hds.gui.export_dialog`, `hds.gui.icd_dialog`, `hds.gui.window_base` |
| R-WALK-09 | `docs/GETTING_STARTED.md` |
| R-WALK-10 | `docs/GETTING_STARTED.md` |
| R-WALK-11 | `docs/GETTING_STARTED.md` |
| R-WALK-12 | `hds.gui.project_commands` |
| R-WALK-13 | `hds.gui.strings` |
| R-WALK-14 | `hds.gui.block_harness_commands` |
| R-WALK-15 | `hds.gui.wires_table` |
| R-WALK-16 | `tools/freeze.py`, `hds.cli`, `tools/release_check.py` |
| R-WALK-17 | `hds.library.device_import`, `hds.signal_rename`, `hds.cli.library_commands`, `hds.gui.device_window`, `tools/flatsat_example.py` |
| R-WALK-18 | `hds.gui.project_diff_dialog`, `hds.gui.strings` |
| R-WALK-19 | `hds.gui.app`, `hds.gui.main_window` |
| R-WALK-20 | `tools/build_installer.py`, `hds.link_pins`, `hds.block_edit.copies` |
| R-A11Y-100 | `hds.gui.dialogs`, `hds.gui.block_editor_actions` |
| R-UPG-04 | `hds.gui.file_commands`, `hds.gui.strings` |
| R-UPG-05 | `hds.gui.file_commands`, `hds.gui.commands` |
| R-UPG-06 | `hds.meta.loading` |
| R-UPG-07 | `hds.cli.harness_export` |
| R-LINK-01 | `hds.link_pins`, `hds.block_verify` |
| R-LINK-02 | `hds.link_pins` |
| R-LINK-03 | `hds.link_pins`, `hds.block_verify` |
| R-LINK-04 | `hds.link_pins` |
| R-LINK-05 | `hds.link_pins` |
| R-LINK-06 | `hds.cli.wires_commands` |
| R-LINK-07 | `hds.gui.link_pins_window`, `hds.gui.block_port_commands`, `hds.gui.go_to` |
| R-LINK-08 | `hds.gui.link_pins_window` |
| R-DOT-01 | `hds.dot_limit`, `hds.adapter`, `hds.export`, `hds.gui.preview_pane`, `tests/test_offline.py` |
| R-DOT-02 | `hds.dot_limit` |
| R-DOT-03 | `hds.dot_limit` |
| R-DOT-04 | `hds.adapter`, `hds.export`, `hds.dot_limit` |
| R-DOT-05 | `hds.cli.harness_export`, `hds.export`, `hds.project_export` |
| R-DOT-06 | `hds.gui.export_dialog`, `hds.gui.strings` |
| R-DOT-07 | `hds.gui.project_export_dialog`, `hds.gui.strings` |
| R-DOT-08 | `hds.gui.preview_pane`, `hds.gui.strings`, `docs/GETTING_STARTED.md` |
| R-DOT-09 | `hds.dot_limit` |
| R-DOT-10 | `tests/dot_diag.py`, `tests/dot_diag.ps1`, `tests/conftest.py` |
| R-DOT-11 | `hds.dot_limit` |
| R-DOT-12 | `hds.gui.export_dialog`, `hds.gui.project_export_dialog`, `hds.project_export`, `hds.cli.harness_export` |
| R-DOT-13 | `hds.gui.preview_pane`, `hds.gui.check_dialog`, `hds.gui.strings` |
| R-DOT-14 | `hds.gui.graphviz_check`, `hds.gui.dialog_commands`, `hds.gui.preview_pane`, `hds.gui.strings` |
| R-DOT-15 | `hds.dot_output`, `hds.dot_limit`, `tests/dot_diag.py` |
| R-PERF-34 | `hds.project_report`, `hds.project_status`, `hds.connection_list`, `hds.ods.retest` |
| R-PERF-35 | `hds.connection_list`, `hds.ods.retest` |
| R-PERF-36 | `hds.odf_read`, `hds.project_report` |
| R-PERF-37 | `hds.ods.fit`, `tests/test_performance.py` |
| R-DOC-92 | `docs/GETTING_STARTED.md` |
| R-DOC-93 | `docs/GETTING_STARTED.md` |
| R-DOC-94 | `docs/GETTING_STARTED.md`, `docs/QUICK_START.md`, `docs/BLOCKS_FORMAT.md` |
| R-DOC-95 | `docs/CLI.md`, `docs/GETTING_STARTED.md` |
| R-DOC-96 | `docs/GETTING_STARTED.md`, `docs/images` |
| R-DOC-97 | `docs/GETTING_STARTED.md` |
| R-PERF-38 | `hds.adapter` |
| R-PERF-39 | `hds.meta.loading` |
| R-PERF-40 | `hds.gui.fill_count` |
| R-PERF-41 | `hds.gui.fill_count` |
| R-PERF-42 | `hds.gui.block_file_commands`, `hds.gui.fill_count` |
| R-PERF-43 | `hds.gui.block_harness_commands`, `hds.gui.block_editor_base`, `hds.block_outputs.labels` |
| R-PERF-46 | `hds.gui.block_editor` |
| R-PERF-44 | `hds.block_outputs.labels`, `hds.block_outputs.router`, `hds.block_outputs.jumps`, `hds.block_verify`, `hds.blocks.files` |
| R-PERF-45 | `hds.gui.block_canvas_base` |
| R-PERF-47 | `hds.gui.block_editor_base`, `hds.gui.block_properties`, `hds.block_outputs.jumps`, `hds.block_outputs.labels`, `hds.pin_rows` |
| R-PERF-48 | `hds.gui.block_drawing_job`, `hds.gui.block_canvas_base` |
| R-PERF-49 | `hds.blocks.files`, `hds.gui.block_file_commands` |
| R-A11Y-96 | `hds.gui.a11y`, `hds.gui.command_search`, `hds.gui.edit_dialogs`, `hds.gui.device_pins_window`, `hds.gui.link_pins_window` |
| R-PERF-31 | `hds.gui.signal_rename_dialog` |
| R-PERF-32 | `hds.gui.signal_rename_dialog`, `hds.signal_rename`, `hds.gui.strings` |
| R-PERF-33 | `hds.gui.signal_rename_dialog`, `hds.gui.dialog_commands` |
| R-INST-01 | `tools/build_installer.py` |
| R-INST-02 | `tools/build_installer.py` |
| R-INST-03 | `tools/build_installer.py` |
| R-INST-04 | `tools/build_installer.py`, `tools/freeze.py` |
| R-INST-05 | `tools/build_installer.py` |
| R-INST-06 | `tools/build_pdfs.py` |
| R-INST-07 | `hds.gui.main_window` |
| R-INST-08 | `hds.gui.main_window` |
| R-DOC-98 | `docs/GETTING_STARTED.md`, `docs/images`, `hds.gui.manual_window` |
| R-DOC-99 | `docs/GETTING_STARTED.md`, `README.md`, `docs/CLI.md` |
| R-DOC-100 | `docs/GETTING_STARTED.md` |
| R-DOC-101 | `docs/GETTING_STARTED.md` |
| R-DOC-102 | `docs/GETTING_STARTED.md` |
| R-DOC-103 | `docs/GETTING_STARTED.md`, `README.md` |
| R-CHKH-02 | `hds.print_sheet`, `hds.drc.print_rules`, `hds.export`, `hds.cli.harness_export` |
| R-CHKH-04 | `hds.export`, `hds.project_export`, `hds.gui.export_dialog` |
| R-CHKH-12 | `hds.export`, `hds.cli.harness_export` |
| R-CHKH-13 | `hds.dot_limit`, `hds.gui.graphviz_check`, `tests/test_offline.py`, `tools/offline_audit.py` |
| R-CHKH-03 | `hds.gui.check_dialog`, `hds.gui.export_dialog`, `hds.drc`, `hds.drc.context`, `hds.drc.print_rules`, `hds.print_sheet` |
| R-A11Y-110 | `hds.gui.export_dialog`, `hds.gui.project_export_dialog`, `hds.gui.a11y` |
| R-CHKH-01 | `hds.gui.signal_rename_dialog`, `hds.gui.strings` |
| R-CHKH-06 | `hds.gui.main_window`, `hds.gui.project_commands`, `hds.gui.start_card`, `hds.gui.strings` |
| R-CHKH-14 | `tests/gui/test_ux_canvas_gui.py` |
| R-A11Y-107 | `hds.gui.go_to` |
| R-CHKH-05 | `hds.link_pins`, `hds.drc` |
| R-CHKH-07 | `hds.link_pins` |
| R-CHKH-08 | `hds.link_pins`, `hds.gui.strings` |
| R-CHKH-09 | `hds.link_pins` |
| R-CHKH-10 | `hds.link_pins`, `hds.cli.wires_commands`, `hds.gui.block_port_commands` |
| R-CHKH-11 | `hds.link_pins`, `hds.gui.block_port_commands`, `hds.gui.link_check_job`, `hds.gui.link_pins_window` |
| R-A11Y-106 | `hds.gui.link_pins_window`, `hds.gui.device_pins_window`, `hds.gui.dialogs` |
| R-A11Y-108 | `hds.gui.link_pins_window`, `hds.gui.strings` |
| R-A11Y-109 | `hds.gui.link_pins_window` |
| R-A11Y-111 | `hds.gui.a11y`, `hds.gui.theme.style` |
| R-A11Y-112 | `hds.gui.a11y`, `hds.gui.theme.style` |
| R-A11Y-113 | `hds.gui.export_dialog` |
| R-REV-01 | `hds.config.loading`, `hds.config.base`, `hds.config.edits`, `hds.drc.release`, `hds.drc`, `hds.cli.config_commands`, `hds.cli.harness_export`, `hds.gui.check_dialog` |
| R-REV-02 | `hds.drc.rules`, `hds.drc`, `hds.config.base`, `hds.cli.parts_commands`, `hds.gui.strings` |
| R-REV-03 | `hds.gui.main_window` |
| R-PATH-01 | `hds.dot_names`, `hds.dot_limit`, `tools/release_check.py` |
| R-PATH-02 | `hds.export`, `hds.dot_names` |
| R-PATH-03 | `hds.dot_names`, `hds.dot_limit`, `hds.export`, `packaging/frozen_entry.py`, `tools/release_check.py` |
| R-PATH-04 | `hds.gui.graphviz_check`, `hds.gui.dialog_commands`, `hds.gui.start_card`, `hds.gui.preview_pane` |
| R-PATH-07 | `hds.dot_names`, `hds.dot_limit` |
| R-PATH-05 | `hds.block_outputs.base`, `src/hds/fonts` |
| R-PATH-06 | `hds.block_outputs.pdf_writer` |
| R-PATH-08 | `hds.gui.recent`, `hds.gui.project_commands` |
| R-PATH-09 | `hds.files` |
| R-PATH-10 | `hds.files` |
| R-A11Y-114 | `hds.gui.dialogs`, `hds.gui.window_base`, `hds.gui.project_commands` |
| R-BLD-60 | `tools/check_vulnerabilities.py` |
| R-BLD-61 | `tools/check_vulnerabilities.py`, `packaging/constraints.txt` |
| R-PERF-52 | `hds.gui.preview_pane` |
| R-PERF-53 | `hds.gui.preview_pane` |
| R-PERF-51 | `hds.gui.plan_reading`, `hds.gui.block_editor_base`, `hds.gui.fill_count`, `hds.ods.results` |
| R-PERF-50 | `hds.config.library_config`, `hds.block_verify` |
| R-PERF-54 | `hds.gui.project_commands` |
| R-PERF-55 | `hds.gui.block_canvas_base`, `hds.gui.block_canvas_items` |
| R-PERF-56 | `hds.gui.block_canvas_base` |
| R-PERF-57 | `hds.gui.block_editor_base` |
| R-PERF-58 | `hds.gui.block_drawing_job`, `hds.gui.block_canvas_base`, `hds.block_outputs.base`, `hds.block_outputs.router`, `hds.block_outputs.labels`, `hds.block_outputs.jumps` |
| R-PERF-59 | `hds.gui.fill_count`, `hds.gui.plan_reading`, `hds.gui.main_window`, `hds.gui.block_canvas`, `hds.gui.harness_canvas` |
| R-PERF-60 | `hds.block_outputs.router` |
| R-PROP-01 | `src/hds/proposal`, `hds.block_harness` |
| R-PROP-02 | `src/hds/proposal`, `hds.block_harness` |
| R-PROP-03 | `src/hds/proposal`, `hds.block_harness` |
| R-PROP-04 | `src/hds/proposal`, `hds.block_harness` |
| R-PROP-05 | `hds.cli.blocks_propose`, `hds.cli.blocks_commands` |
| R-PROP-06 | `hds.gui.proposal_dialog`, `hds.gui.block_harness_commands`, `hds.gui.block_editor_actions` |
| R-PROP-07 | `hds.gui.proposal_dialog`, `hds.proposal.search` |
| R-PERF-61 | `hds.gui.block_canvas_base`, `hds.gui.block_canvas_items`, `hds.blocks.structure`, `hds.gui.fill_count`, `hds.gui.block_drawing_job` |
| R-PROP-08 | `src/hds/proposal` |
| R-PROP-09 | `hds.proposal.links`, `hds.gui.proposal_dialog` |
| R-PROP-10 | `src/hds/proposal`, `hds.block_harness`, `hds.gui.proposal_dialog` |
| R-PROP-11 | `hds.proposal.links`, `hds.gui.proposal_dialog` |
| R-PROP-12 | `hds.gui.proposal_dialog` |
| R-PROP-13 | `hds.proposal.links`, `hds.cli.blocks_propose` |
| R-PROP-14 | `hds.proposal`, `hds.gui.proposal_dialog`, `hds.cli.blocks_propose` |
| R-PERF-67 | `hds.gui.harness_reading`, `hds.gui.block_editor_base`, `hds.gui.block_file_commands`, `hds.gui.app` |
| R-PERF-68 | `hds.gui.block_file_commands` |
| R-PERF-69 | `hds.thread_output`, `hds.adapter`, `hds.export`, `hds.yaml_writer.values` |
| R-PERF-62 | `hds.block_outputs.lanes`, `hds.block_outputs.router` |
| R-PERF-82 | `hds.gui.preview_pane`, `hds.gui.main_window` |
| R-PERF-80 | `hds.project_rename`, `hds.gui.inspector_base`, `hds.gui.inspector`, `hds.gui.cell_table` |
| R-PERF-81 | `hds.gui.pin_matrix_tab`, `hds.gui.cell_table`, `hds.gui.strings` |
| R-PERF-72 | `hds.block_verify`, `hds.blocks.model`, `hds.blocks.structure`, `hds.block_edit.base` |
| R-PERF-71 | `hds.gui.gc_quiet`, `hds.gui.block_file_commands`, `hds.gui.system_tab` |
| R-PERF-70 | `hds.connection_list`, `hds.interfaces`, `hds.block_verify`, `hds.free_pins` |
| R-PROP-15 | `hds.meta.base`, `hds.meta.records`, `hds.drc.diagram_rules`, `hds.block_harness`, `hds.proposal.links`, `tools/flatsat_example.py` |
| R-PROP-16 | `hds.gui.inspector_fields`, `hds.gui.new_device_dialog`, `hds.library.device_data` |
| R-PERF-83 | `hds.gui.preview_pane`, `hds.gui.fill_count` |
| R-PROP-17 | `hds.vocabulary.base`, `hds.vocabulary.reading`, `hds.vocabulary.edits`, `hds.vocabulary.writing`, `hds.cli.types_commands` |
| R-PROP-18 | `hds.proposal.links`, `hds.proposal`, `hds.gui.types_dialog` |
| R-PROP-19 | `hds.proposal.project`, `hds.cli.blocks_propose`, `hds.standards` |
| R-PROP-20 | `hds.gui.proposal_dialog` |
| R-PROP-21 | `hds.proposal`, `hds.proposal.project`, `hds.cli.types_commands`, `hds.gui.types_dialog` |
| R-PROP-22 | `hds.gui.new_device_dialog`, `hds.gui.inspector_base`, `hds.gui.inspector_fields` |
| R-PROP-23 | `hds.gui.proposal_dialog`, `hds.cli.blocks_propose`, `hds.schema` |
| R-PROP-24 | `hds.gui.proposal_dialog` |
| R-PROP-25 | `hds.proposal.links`, `hds.library.reading`, `hds.cli.library_commands`, `hds.cli.types_commands`, `hds.gui.types_dialog`, `hds.types_edit` |
| R-PROP-26 | `hds.proposal.project`, `hds.schema`, `hds.cli.blocks_propose`, `hds.gui.proposal_dialog` |
| R-PROP-27 | `hds.gui.proposal_dialog`, `hds.gui.block_harness_commands`, `hds.gui.block_editor`, `hds.gui.block_editor_base` |
| R-PROP-28 | `hds.gui.proposal_dialog`, `hds.gui.block_harness_commands` |
| R-PROP-29 | `hds.proposal`, `hds.gui.proposal_dialog` |
| R-PROP-30 | `hds.gui.strings`, `hds.gui.proposal_dialog` |
| R-PROP-31 | `hds.proposal` |
| R-ISSUE-01 | `.github/ISSUE_TEMPLATE` |
| R-ISSUE-02 | `.github/ISSUE_TEMPLATE` |
| R-PERF-85 | `hds.open_values`, `hds.ods.plan.workbook`, `hds.ods.layout53.harness_sheet`, `hds.ods.layout53.cover_notes` |
| R-PERF-84 | `hds.gui.cell_table` |
| R-CHKI-01 | `hds.gui.block_editor_base`, `hds.gui.block_file_commands`, `hds.gui.block_harness_commands`, `hds.gui.block_editor` |
| R-CHKI-05 | `hds.free_pins`, `hds.device_pins`, `hds.mate_sheet`, `hds.gui.block_port_commands` |
| R-CHKI-02 | `hds.gui.gc_quiet`, `hds.gui.system_tab` |
| R-CHKI-04 | `hds.gui.block_editor_base` |
| R-CHKI-03 | `hds.gui.link_pins_window`, `hds.gui.strings` |
| R-CHKI-07 | `hds.blocks.model` |
| R-CREDIT-01 | `CREDITS.md` |
| R-CREDIT-02 | `DISCLAIMER.md`, `README.md` |
| R-CREDIT-03 | `hds.gui.strings` |
| R-CREDIT-04 | `tools/freeze.py` |
| R-CREDIT-05 | `tools/build_pdfs.py` |
| R-CREDIT-06 | `hds`, `hds.harness_pdf`, `hds.block_outputs.pdf_writer` |
| R-CHKI-06 | `hds.gui.block_editor_head`, `hds.gui.block_editor`, `hds.gui.strings` |
| R-PERF-86 | `hds.gui.harness_canvas_sync`, `hds.gui.harness_canvas_items`, `hds.gui.inspector_sections`, `hds.gui.wires_table`, `hds.yaml_writer.document` |
| R-A11Y-120 | `hds.gui.block_editor_head`, `hds.gui.block_editor_base` |
| R-A11Y-121 | `hds.gui.block_editor_base`, `hds.gui.block_canvas_base`, `hds.gui.block_editor_head` |
| R-A11Y-122 | `hds.gui.link_pins_window` |
| R-PERF-92 | `hds.gui.inspector`, `hds.gui.harness_canvas_items`, `hds.gui.harness_canvas_sync` |
| R-PERF-93 | `hds.yaml_writer.document`, `hds.yaml_writer.values` |
| R-PERF-87 | `hds.meta.loading`, `hds.yaml_writer.document` |
| R-PERF-88 | `hds.free_pins` |
| R-PERF-89 | `hds.block_outputs.picture`, `hds.gui.block_drawing_job`, `hds.gui.block_canvas_view` |
| R-PERF-90 | `hds.gui.fill_count`, `hds.gui.block_drawing_job`, `hds.gui.window_base`, `hds.block_outputs.picture`, `hds.block_outputs.labels` |
| R-SRC-01 | `tools/source_archives.py`, `.github/workflows/release.yml` |
| R-SRC-02 | `tools/source_archives.py`, `packaging/sources-windows.json` |
| R-SRC-03 | `tools/freeze.py`, `.github/workflows/release.yml`, `.github/workflows/ci.yml`, `.github/workflows/release-check.yml` |
| R-SRC-04 | `tools/collect_licences.py`, `tools/freeze.py` |
| R-SRC-05 | `tools/qt_notices.py`, `tools/freeze.py`, `packaging/licences/qt/qt-third-party-linux.txt`, `packaging/licences/qt/qt-third-party-windows.txt` |
| R-LAG-01 | `hds.ods.plan.workbook`, `hds.ods.odf`, `hds.ods.verify.other_sheets` |
| R-LAG-02 | `hds.ods.plan.workbook` |
| R-LAG-03 | `hds.ods.carry` |
| R-LAG-04 | `hds.ods.results`, `hds.ods.retest`, `hds.ods.plan.workbook` |
| R-SRC-06 | `tools/source_archives.py`, `packaging/sources-windows.json` |
| R-SRC-07 | `tools/freeze.py`, `tools/source_archives.py` |
| R-SRC-08 | `tools/runtime_deps.py`, `tools/freeze.py` |
| R-PERF-91 | `hds.gui.preview_pane` |
| R-PERF-100 | `hds.count_cache`, `hds.gui.fill_count` |
| R-PERF-101 | `hds.gui.harness_reading`, `hds.gui.fill_count`, `hds.connection_list` |
| R-WA-05 | `hds.gui.inspector` |
| R-WA-04 | `hds.gui.harness_canvas_base` |
| R-WA-03 | `hds.yaml_writer.document` |
| R-WHEEL-01 | `hds.gui.wheel_guard`, `hds.gui.theme.style`, `hds.gui.block_fields` |
| R-WHEEL-02 | `hds.gui.wheel_guard` |
| R-WHEEL-03 | `hds.gui.wheel_guard`, `hds.gui.theme.style` |
| R-UPG-10 | `hds.newer_files`, `src/hds/meta`, `hds.vocabulary.reading`, `hds.blocks.base`, `hds.config.loading`, `hds.config.library_config`, `hds.proposal.project`, `hds.standards` |
| R-UPG-11 | `hds.gui.system_tab`, `hds.gui.project_commands` |
| R-UPG-12 | `hds.gui.file_commands`, `hds.gui.edit_commands`, `hds.gui.inspector_base`, `hds.gui.commands` |
| R-UPG-13 | `hds.standards` |
| R-UPG-14 | `hds.types_edit`, `hds.cli.blocks_propose`, `hds.gui.proposal_dialog`, `hds.gui.inspector_base`, `hds.gui.new_device_dialog`, `hds.gui.library_window` |
| R-UPG-15 | `hds.blocks.problems`, `hds.cli.blocks_commands`, `hds.gui.block_editor_base` |
| R-UPG-16 | `hds.provenance`, `hds.newer_files`, `hds.gui.export_dialog` |
| R-UPG-17 | `tools/build_installer.py` |
| R-UPG-18 | `hds.gui.file_commands`, `hds.gui.main_window` |
| R-LIC-03 | `tools/freeze.py`, `packaging/licences/windows/msvc-runtime.txt` |
| R-LIC-04 | `tools/freeze.py`, `packaging/licences/python/incorporated-3.14.txt` |
| R-LIC-05 | `tools/freeze.py` |
| R-LIC-06 | `tools/freeze.py`, `tools/gen_sbom.py` |
| R-LIC-07 | `pyproject.toml`, `tools/release_check.py` |
| R-LIC-08 | `tools/freeze.py` |
| R-LIC-10 | `CREDITS.md` |
| R-LIC-12 | `tools/source_archives.py` |
| R-UPG-19 | `tools/build_pdfs.py` |
| R-HF-110 | `hds.gui.inspector_base` |
| R-HF-111 | `hds.gui.inspector_base`, `hds.gui.pin_table`, `hds.gui.strings` |
| R-HF-112 | `hds.gui.types_dialog`, `hds.gui.standards_dialog`, `hds.gui.strings` |
| R-HF-113 | `hds.gui.standards_dialog`, `hds.gui.strings` |
| R-HF-114 | `hds.gui.edit_dialogs` |
| R-HF-115 | `hds.gui.yaml_words_note` |
| R-HF-116 | `hds.gui.export_dialog`, `hds.gui.pdf_option` |
| R-HF-117 | `hds.gui.menu_search` |
| R-HF-118 | `docs/GETTING_STARTED.md` |
| R-HF-119 | `src/hds/examples/flatsat/system.blocks.yaml` |
| R-A11Y-123 | `hds.gui.proposal_dialog`, `hds.gui.strings` |
| R-A11Y-124 | `hds.gui.proposal_dialog`, `hds.gui.strings` |
| R-A11Y-125 | `hds.gui.proposal_dialog` |
| R-A11Y-126 | `hds.gui.proposal_dialog`, `hds.gui.strings` |
| R-A11Y-127 | `hds.gui.start_card` |
| R-A11Y-128 | `hds.gui.types_dialog`, `hds.gui.strings` |
| R-VISF-59 | `hds.gui.proposal_dialog`, `hds.gui.strings` |
| R-VISF-60 | `hds.gui.proposal_dialog` |
| R-VISF-61 | `hds.gui.types_dialog` |
| R-VISF-62 | `hds.gui.proposal_dialog` |
| R-VISF-63 | `hds.gui.strings` |
| R-CREDIT-07 | `hds.print_sheet`, `hds.harness_pdf`, `hds.block_outputs.pdf_writer`, `hds.overview_pdf` |
| R-HF-100 | `hds.provenance`, `hds.gui.main_window` |
| R-HF-101 | `docs/GETTING_STARTED.md`, `docs/CLI.md` |
| R-HF-102 | `hds.open_values`, `hds.ods.plan.workbook`, `hds.gui.fill_count`, `hds.gui.block_file_commands` |
| R-HF-103 | `hds.gui.block_editor_head` |
| R-HF-104 | `hds.gui.wires_table`, `hds.yaml_writer.connectors` |
| R-PROP-32 | `hds.gui.proposal_dialog`, `hds.gui.block_harness_commands` |
| R-PROP-33 | `hds.gui.proposal_dialog` |
| R-PROP-34 | `hds.gui.block_harness_commands`, `hds.gui.block_editor_base`, `hds.gui.block_canvas_commands`, `hds.gui.proposal_dialog` |
| R-PROP-35 | `hds.gui.proposal_dialog`, `hds.gui.block_harness_commands` |
| R-PROP-36 | `hds.gui.block_harness_commands`, `hds.gui.proposal_dialog`, `hds.gui.strings` |
| R-PERF-120 | `hds.gui.harness_reading`, `hds.gui.block_editor_base` |
| R-PERF-121 | `hds.blocks.files` |
| R-PERF-122 | `hds.gui.block_canvas_view` |
| R-PERF-123 | `hds.gui.fill_count`, `hds.gui.main_window`, `hds.gui.block_drawing_job` |
| R-PERF-124 | `hds.gui.gc_quiet`, `hds.gui.harness_reading` |
| R-CHKK-01 | `hds.yaml_writer.document`, `hds.gui.wires_table` |
| R-CHKK-02 | `hds.gui.wires_table`, `hds.gui.strings` |
| R-CHKK-03 | `hds.gui.wires_table`, `hds.gui.strings` |
| R-CHKK-04 | `hds.gui.proposal_dialog` |
| R-CHKK-05 | `hds.gui.dialogs` |
| R-CHKK-06 | `hds.dot_output` |
| R-PERF-125 | `hds.block_outputs.router`, `hds.gui.block_canvas_view` |
| R-PERF-126 | `hds.gui.block_canvas_view` |
| R-PERF-127 | `hds.gui.block_harness_commands` |
| R-PERF-140 | `hds.block_outputs.labels` |
| R-PERF-141 | `hds.block_outputs.labels` |
| R-WIN42-01 | `hds.gui.proposal_dialog` |
| R-WIN42-02 | `hds.gui.graphviz_check`, `hds.gui.dialog_commands`, `hds.gui.main_window` |
| R-WIN42-07 | `hds.gui.proposal_dialog`, `hds.gui.strings` |
| R-WIN42-06 | `hds.gui.main_window`, `hds.gui.file_commands`, `hds.gui.strings` |
| R-WIN42-05 | `hds.gui.text_view` |
| R-LIC-13 | `hds.gui.strings` |
| R-LIC-14 | `tools/build_installer.py` |
| R-W422-01 | `hds.gui.manual_window`, `hds.gui.a11y` |
| R-W422-02 | `hds.gui.text_view` |
| R-W422-03 | `hds.gui.text_view` |
| R-W422-04 | `hds.gui.dialogs` |
| R-W422-05 | `hds.gui.proposal_dialog` |
| R-DOC-104 | `.github/workflows/release.yml` |
| R-DOC-105 | `README.md`, `docs/videos`, `CREDITS.md`, `DISCLAIMER.md`, `docs/GETTING_STARTED.md` |
| R-E2EA-01 | `hds.gui.commands`, `hds.gui.crash_copies` |
| R-E2EA-02 | `hds.files`, `hds.gui.commands`, `hds.gui.crash_copies` |
| R-E2EA-03 | `hds.gui.commands`, `hds.gui.dialog_commands` |
| R-E2EA-04 | `hds.gui.commands`, `hds.gui.file_commands` |
| R-E2EA-05 | `hds.gui.file_commands` |
| R-E2EA-06 | `hds.gui.crash_copies` |
| R-E2EA-07 | `hds.gui.commands` |
| R-E2EA-08 | `hds.gui.commands`, `hds.gui.file_commands` |
| R-E2EA-09 | `hds.gui.commands` |
| R-E2EA-10 | `hds.files`, `hds.gui.file_commands` |
| R-E2EA-11 | `hds.file_names`, `hds.gui.file_commands` |
| R-E2EB-01 | `hds.gui.block_file_commands` |
| R-E2EB-02 | `hds.gui.block_editor_head`, `hds.gui.block_file_commands` |
| R-E2EB-03 | `hds.gui.block_file_commands` |
| R-E2EB-04 | `hds.block_harness`, `hds.library.device_data` |
| R-E2EB-05 | `hds.block_harness` |
| R-E2EB-06 | `hds.block_edit.copies`, `hds.gui.block_port_commands` |
| R-E2EB-07 | `hds.gui.block_harness_commands` |
| R-E2EB-08 | `hds.gui.block_harness_commands` |
| R-VIS10-01 | `hds.gui.main_window` |
| R-VIS10-02 | `hds.gui.preview_pane` |
| R-VIS10-03 | `hds.gui.dialogs`, `hds.gui.block_editor_actions` |
| R-VIS10-04 | `hds.gui.block_file_commands`, `hds.gui.block_editor_actions`, `hds.gui.icons` |
| R-VIS10-05 | `hds.gui.dialogs`, `hds.gui.proposal_dialog` |
| R-VIS10-06 | `hds.gui.project_diff_dialog`, `hds.gui.project_parts_dialog`, `hds.gui.edit_dialogs`, `hds.gui.a11y` |
| R-VIS10-07 | `hds.gui.block_harness_commands`, `hds.gui.device_window_base` |
| R-VIS10-08 | `hds.gui.app` |
| R-VIS10-09 | `hds.gui.pin_matrix_tab` |
| R-VIS10-10 | `hds.gui.theme.qss`, `hds.gui.change_register_dialog`, `hds.gui.types_dialog`, `hds.gui.check_dialog`, `hds.gui.block_harness_commands`, `hds.gui.block_dialogs`, `hds.gui.import_list_dialog` |
| R-VIS10-11 | `hds.gui.system_tab`, `hds.gui.dialogs`, `hds.gui.edit_dialogs`, `hds.gui.command_search`, `hds.gui.standards_dialog` |
| R-VIS10-12 | `hds.gui.main_window`, `hds.gui.inspector`, `hds.gui.inspector_widgets`, `hds.gui.inspector_sections`, `hds.gui.harness_fields` |
| R-VIS10-13 | `hds.gui.harness_canvas_items` |
| R-VIS10-14 | `hds.gui.harness_canvas_base` |
| R-VIS10-15 | `hds.gui.proposal_dialog`, `hds.gui.icons` |
| R-VIS10-40 | `hds.ods.layout53.base`, `hds.ods.layout53.harness_sheet`, `hds.ods.plan.base`, `hds.ods.verify53.base`, `hds.ods.verify.checking` |
| R-VIS10-41 | `hds.overview_pdf`, `hds.harness_pdf`, `hds.block_outputs.pdf_writer`, `hds.print_sheet` |
| R-VIS10-42 | `tools/flatsat_example.py`, `src/hds/examples/flatsat/logo/example-logo.png` |
| R-VIS10-20 | `hds.gui.window_header`, `hds.gui.dialogs` |
| R-VIS10-21 | `hds.gui.window_header`, `hds.gui.strings` |
| R-VIS10-22 | `hds.gui.window_header` |
| R-VIS10-23 | `hds.gui.window_header` |
| R-VIS10-24 | `hds.gui.window_header`, `hds.gui.block_harness_commands` |
| R-VIS10-25 | `hds.gui.theme.qss` |
| R-VIS10-26 | `hds.gui.window_header`, `hds.gui.dialog_commands` |
| R-E2EC-01 | `hds.ods.verify.wire_sheets` |
| R-E2EC-02 | `hds.drawn_texts`, `hds.drc.review_rules`, `hds.config.base` |
| R-E2EC-03 | `hds.gui.commands`, `hds.drawn_texts` |
| R-E2EC-04 | `hds.export`, `hds.gui.preview_pane`, `hds.drawn_texts` |
| R-E2EC-05 | `hds.adapter` |
| R-E2EC-06 | `hds.adapter`, `hds.meta.loading` |
| R-E2EC-07 | `hds.gui.wires_table` |
| R-E2ED-01 | `hds.types_edit` |
| R-E2ED-02 | `hds.standards`, `hds.types_edit` |
| R-E2ED-03 | `hds.drc.library_rules`, `hds.gui.strings` |
| R-E2ED-04 | `hds.project_rename` |
| R-E2ED-05 | `hds.signal_rename` |
| R-E2ED-06 | `hds.gui.block_file_commands`, `hds.gui.dialog_commands` |
| R-E2ED-07 | `hds.cli.blocks_commands` |
| R-PERF-130 | `hds.drc.electrical` |
| R-PERF-131 | `hds.adapter`, `hds.drc.context`, `hds.drc.electrical` |
| R-PERF-132 | `hds.drc.diagram_rules`, `hds.project_status`, `hds.open_values`, `hds.project_report`, `hds.cli.harness_export` |
| R-PERF-133 | `hds.drc.diagram_rules` |
| R-PERF-134 | `hds.drc`, `hds.export` |
| R-PERF-150 | `hds.gui.go_to`, `hds.gui.dialog_commands` |
| R-PERF-151 | `hds.device_pins` |
| R-PERF-152 | `hds.gui.go_to_warm`, `hds.gui.dialog_commands`, `hds.gui.block_port_commands`, `hds.gui.system_tab`, `hds.gui.main_window` |
| R-PERF-153 | `hds.gui.block_editor_actions`, `hds.block_verify`, `hds.block_tie` |
| R-PERF-154 | `hds.block_outputs.routes`, `hds.block_outputs.jumps` |
| R-PERF-155 | `hds.blocks.structure`, `hds.block_ports`, `hds.gui.block_canvas_view` |
| R-PERF-156 | `hds.gui.app`, `hds.gui.system_tab`, `hds.gui.block_file_commands`, `hds.gui.block_editor_base` |
| R-VIS10-16 | `hds.gui.window_base`, `hds.gui.window_actions` |
| R-VIS10-17 | `hds.gui.block_canvas_view` |
| R-VIS10-18 | `hds.gui.block_editor_head`, `hds.ods.results` |
| R-VIS10-19 | `hds.gui.block_canvas_items` |
| R-REC-01 | `hds.config.edits`, `hds.gui.config_dialog` |
| R-REC-02 | `hds.gui.config_dialog` |
| R-REC-03 | `hds.gui.config_dialog`, `hds.gui.dialog_commands` |
| R-REC-04 | `hds.gui.dialog_commands` |
| R-REC-05 | `hds.config.edits`, `hds.gui.part_list_dialog` |
| R-REC-06 | `hds.drc.parts`, `hds.gui.part_list_dialog`, `hds.gui.config_dialog` |
| R-REC-07 | `hds.config.value_checks`, `hds.gui.config_dialog` |
| R-REC-08 | `hds.gui.config_value_editor`, `hds.config.edits`, `hds.gui.config_dialog` |
| R-REC-20 | `hds.gui.window_actions`, `hds.gui.start_card` |
| R-RECD-03 | `hds.vocabulary.edits` |
| R-RECD-02 | `hds.gui.block_canvas_commands` |
| R-RECD-01 | `hds.blocks.model`, `hds.block_tie`, `hds.gui.block_properties`, `hds.gui.block_editor_actions` |
| R-REC-10 | `hds.gui.inspector_fields`, `hds.gui.inspector`, `hds.yaml_writer.wires`, `hds.gui.dialogs` |
| R-REC-11 | `hds.yaml_writer.wires`, `hds.gui.empty_cables`, `hds.gui.inspector_base`, `hds.gui.wires_table` |
| R-REC-12 | `hds.gui.inspector_fields`, `hds.gui.inspector_sections`, `hds.yaml_writer`, `hds.yaml_writer.values` |
| R-REC-15 | `hds.yaml_writer.wires`, `hds.gui.edit_commands` |
| R-REC-16 | `hds.gui.device_window_base`, `hds.gui.new_device_dialog` |
| R-REC-17 | `hds.gui.inspector_sections`, `hds.gui.inspector_base`, `hds.gui.main_window` |
| R-REC-18 | `hds.gui.types_dialog`, `hds.vocabulary.base`, `tools/flatsat_example.py`, `src/hds/examples` |
| R-REC-19 | `hds.gui.compare_dialog`, `hds.diff` |
| R-REC-21 | `docs/example_coverage.csv`, `tests/test_example_coverage.py` |
| R-PERF-160 | `hds.meta.loading` |
| R-PERF-161 | `hds.project_export`, `hds.cli.harness_export`, `hds.gui.project_export_dialog` |
| R-PERF-162 | `hds.project_export`, `hds.export` |
| R-PERF-163 | `hds.ods.odf` |
| R-PERF-164 | `hds.ods.odf`, `hds.project_report` |
| R-PERF-165 | `hds.yaml_writer.document` |
| R-PERF-166 | `hds.interfaces`, `hds.block_verify` |
| R-REC-22 | `hds.gui.proposal_dialog` |
| R-VAL3-10 | `hds.proposal` |
| R-VAL3-11 | `hds.gui.system_tab`, `hds.gui.block_file_commands`, `hds.gui.report_dialog` |
| R-VAL3-09 | `hds.proposal` |
| R-VAL3-01 | `hds.block_outputs.router`, `hds.block_outputs.jumps`, `hds.cli.blocks_drawing`, `hds.gui.block_editor_actions` |
| R-VAL3-02 | `hds.block_outputs.jumps`, `hds.block_outputs.picture` |
| R-VAL3-03 | `hds.blocks.problems` |
| R-VAL3-13 | `hds.block_outputs.routes`, `hds.block_outputs.jumps`, `hds.blocks.problems` |
| R-VAL3-14 | `hds.drc`, `hds.drc.report` |
| R-V645R-01 | `hds.config.edits`, `hds.gui.config_dialog`, `hds.gui.config_parts_view` |
| R-V645R-02 | `hds.gui.project_commands`, `hds.gui.dialog_commands`, `hds.gui.config_dialog`, `hds.gui.types_dialog`, `hds.gui.file_commands` |
| R-V645R-06 | `hds.config.edits`, `hds.config.loading`, `hds.gui.config_parts_view`, `hds.gui.file_commands` |
| R-V645E-01 | `hds.gui.block_editor_base`, `hds.gui.block_file_commands` |
| R-V645E-02 | `hds.gui.block_file_commands` |
| R-V645E-03 | `hds.gui.block_editor_base` |
| R-V645R-03 | `hds.project_rename`, `hds.block_tie` |
| R-VAL3-15 | `hds.gui.recent`, `hds.gui.app` |
| R-VAL2-01 | `hds.signal_rename`, `hds.wires_io` |
| R-VAL2-02 | `hds.print_sheet`, `hds.harness_pdf`, `hds.export` |
| R-VAL2-03 | `hds.harness_pdf` |
| R-VAL2-05 | `hds.print_sheet`, `hds.export` |
| R-VAL2-06 | `hds.yaml_writer.wires` |
| R-VAL2-08 | `hds.odf_read` |
| R-VAL2-09 | `hds.drc.parts` |
| R-VAL2-10 | `hds.library.device_import` |
| R-VAL2-11 | `hds.harness_pdf` |
| R-FACE-11 | `hds.pin_face`, `hds.pin_rows` |
| R-VAL1-01 | `hds.config.base` |
| R-VAL1-02 | `hds.drawn_texts`, `hds.drc.print_rules` |
| R-VAL1-03 | `hds.adapter`, `hds.yaml_words` |
| R-VAL1-04 | `hds.drc.report`, `hds.drc.context`, `hds.drc.rules`, `hds.drc.standard_rules`, `hds.gui.check_dialog`, `hds.ods.plan.workbook`, `hds.ods.verify.other_sheets` |
| R-VAL1-05 | `hds.vocabulary.base`, `hds.vocabulary.writing` |
| R-VAL1-06 | `hds.signal_names` |
| R-VAL1-07 | `hds.config.base`, `hds.drc`, `hds.drc.workmanship_rules` |
| R-VAL1-11 | `hds.budget`, `hds.ods.verify.base`, `hds.ods.verify.wire_sheets` |
| R-VAL1-12 | `hds.drc.report` |
| R-VAL1-14 | `hds.drc.rules`, `hds.drc.standard_rules`, `hds.drc` |
| R-V645F4-01 | `hds.adapter`, `hds.drc.numbers` |
| R-V645F4-02 | `hds.adapter` |
| R-V645F4-03 | `hds.drawn_texts` |
| R-V645F4-04 | `hds.drawn_texts`, `hds.drc.print_rules`, `hds.gui.inspector_sections` |
| R-V645F4-05 | `hds.gui.untitled`, `hds.gui.crash_copies`, `hds.gui.file_commands`, `hds.gui.start_card` |
| R-V645F4-06 | `hds.gui.file_commands` |
| R-V645F4-07 | `hds.gui.file_commands` |
| R-V645F4-08 | `hds.gui.file_commands`, `hds.block_harness` |
| R-V645F4-09 | `hds.files` |
| R-PERF-170 | `hds.gui.fill_count`, `hds.gui.go_to_warm`, `hds.gui.block_port_commands` |
| R-PERF-171 | `hds.gui.fill_count`, `hds.gui.go_to_warm` |
| R-PERF-172 | `hds.give_way`, `hds.connection_list`, `hds.free_pins`, `hds.signal_rows`, `hds.part_uses`, `hds.gui.go_to` |
| R-PERF-173 | `hds.gui.go_to_warm`, `hds.gui.main_window` |
| R-PERF-174 | `hds.gui.main_window`, `hds.gui.go_to`, `hds.connection_list`, `hds.signal_rows`, `hds.device_pins` |
| R-V645V-01 | `hds.gui.message_box`, `hds.gui.theme.style` |
| R-V645V-02 | `hds.gui.block_harness_commands` |
| R-V645V-03 | `hds.gui.inspector_sections` |
| R-V645V-04 | `hds.gui.config_value_editor`, `hds.gui.part_list_dialog` |
| R-V645V-05 | `hds.gui.pin_matrix_tab` |
| R-V645V-06 | `hds.block_verify` |
| R-V645V-07 | `hds.block_outputs.labels`, `hds.block_outputs.picture` |
| R-V645S-04 | `hds.export`, `hds.project_export` |
| R-V645S-05 | `hds.export`, `hds.project_export`, `hds.project_status`, `hds.cli.harness_export`, `hds.gui.export_dialog` |
| R-V645S-06 | `hds.project_export`, `hds.cli.harness_export`, `hds.gui.project_export_dialog` |
| R-V645U-01 | `hds.provenance`, `hds.ods.carry`, `hds.ods.results`, `hds.export`, `hds.cli.harness_export`, `hds.gui.export_dialog` |
| R-V645R-04 | `hds.diff`, `hds.gui.strings` |
| R-V645R-05 | `hds.diff` |
| R-V645B-01 | `hds.block_harness`, `hds.gui.block_harness_commands` |
| R-V645B-02 | `hds.gui.inspector_fields`, `hds.gui.inspector_base`, `hds.gui.harness_canvas`, `hds.gui.harness_arrange` |
| R-V645B-03 | `hds.block_harness` |
| R-VAL2-04 | `hds.pdf_fonts`, `hds.truetype`, `hds.block_outputs.pdf_writer`, `hds.harness_pdf` |
| R-V645B-04 | `hds.block_harness` |
| R-V645B-05 | `hds.drc.electrical`, `hds.drc.diagram_rules` |
| R-PREF-01 | `hds.gui.preferences_dialog`, `hds.gui.window_actions` |
| R-PREF-02 | `hds.gui.preferences`, `hds.gui.app` |
| R-PREF-03 | `hds.gui.theme.manager`, `hds.gui.preferences` |
| R-PREF-04 | `hds.gui.preferences`, `hds.gui.change_register_dialog`, `hds.gui.check_dialog` |
| R-PREF-05 | `hds.gui.preferences_dialog` |
| R-PREF-06 | `hds.gui.preferences`, `hds.gui.preferences_dialog` |
| R-DP47-01 | `hds.config.edits`, `hds.cli.config_commands` |
| R-DP47-02 | `hds.config.loading`, `hds.config.edits` |
| R-DP47-03 | `hds.config.edits`, `hds.export` |
| R-DP47-04 | `tools/build_installer.py` |
| R-DP47-05 | `tools/offline_audit_allow.json`, `hds.git_show`, `.github/workflows/release.yml`, `packaging/constraints.txt`, `tools/collect_licences.py` |
| R-KIND48-01 | `hds.config.loading`, `hds.config.base` |
| R-KIND48-02 | `hds.config.edits`, `hds.cli.config_commands` |
| R-KIND48-03 | `hds.provenance`, `hds.ods.plan.wire_rows`, `hds.ods.verify.other_sheets`, `hds.config.loading`, `hds.change_register` |
