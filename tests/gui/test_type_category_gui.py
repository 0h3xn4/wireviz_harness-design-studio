"""The category of an interface type in the Types window (decision D5).

The devices and connectors are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import pytest

from hds.gui import strings as S
from hds.gui.types_dialog import EntryDialog
from hds.vocabulary import InterfaceType, TypesError


def test_the_form_of_an_interface_type_has_the_category(qtbot: object) -> None:
    new = EntryDialog("interface_types", None)
    qtbot.addWidget(new)  # type: ignore[attr-defined]
    assert new.category_field.text() == "" and new.category_field.toolTip() == S.TYPES_CATEGORY_TIP
    new.key.setText("fibre feed")
    new.category_field.setText(" signal ")
    got = new.entry(None)
    assert isinstance(got, InterfaceType) and got.category == "signal"
    again = EntryDialog("interface_types", got)
    qtbot.addWidget(again)  # type: ignore[attr-defined]
    assert again.category_field.text() == "signal"
    again.category_field.setText("")
    cleared = again.entry(got)
    assert isinstance(cleared, InterfaceType) and cleared.category is None
    again.category_field.setText("power, signal")
    with pytest.raises(TypesError):
        again.entry(got)
    block = EntryDialog("block_types", None)
    qtbot.addWidget(block)  # type: ignore[attr-defined]
    assert not block.category_field.isVisibleTo(block)
