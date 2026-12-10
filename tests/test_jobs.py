import evenkeel_os_jobs as jobs


def test_a_mark_is_saved_with_its_folder_made_the_first_time(monkeypatch, tmp_path):
    monkeypatch.setattr(jobs, "STATE", tmp_path / "state")
    jobs.remember(tmp_path / "state" / "seen")
    assert (tmp_path / "state" / "seen").read_text() == ""


def test_a_note_is_saved_with_what_it_says(monkeypatch, tmp_path):
    monkeypatch.setattr(jobs, "STATE", tmp_path)
    jobs.remember(tmp_path / "shown", "1234")
    assert (tmp_path / "shown").read_text() == "1234"


def test_setup_done_is_saved_where_home_looks_for_it(monkeypatch, tmp_path):
    monkeypatch.setattr(jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(jobs, "SETUP_DONE", tmp_path / "state" / "setup-done")
    jobs.setup_done()
    assert jobs.SETUP_DONE.exists()
