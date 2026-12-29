from pathlib import Path


def test_collects_only_the_selected_checkout_when_parent_pytest_configuration_is_invalid(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from rehearsal_inventory import collect

    checkout = tmp_path / "selected"
    checkout.mkdir()
    (checkout / "test_selected.py").write_text(
        "def test_local(): pass\n"
        "def test_filtered_by_parent(): pass\n"
    )
    (tmp_path / "test_other.py").write_text("def test_other(): pass\n")
    (tmp_path / "pytest.ini").write_text("[invalid section\n")
    (tmp_path / "conftest.py").write_text(
        "def pytest_collection_modifyitems(items):\n"
        "    items[:] = [item for item in items if item.name != 'test_filtered_by_parent']\n"
    )

    assert sorted(collect(checkout)) == [
        "test_selected.py::test_filtered_by_parent",
        "test_selected.py::test_local",
    ]
