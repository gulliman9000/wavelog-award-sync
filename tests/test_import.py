
import pytest

from wavelog_award_sync.adif import parse_adif
from wavelog_award_sync.awards import classify_awards
from wavelog_award_sync.database import Database
from wavelog_award_sync.repository import AwardRepository


def make_classified(adif):
    return classify_awards(parse_adif(adif)[0])


def make_repository(tmp_path):
    database = Database(tmp_path / "import_test.db")
    database.initialize()
    return AwardRepository(database)


def sample_qso(
    time="082000",
    reference="VKFF-6670",
    activator_reference=None,
):
    adif = (
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        f"<TIME_ON:{len(time)}>{time}"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        f"<WWFF_REF:{len(reference)}>{reference}"
    )

    if activator_reference:
        adif += (
            f"<MY_WWFF_REF:{len(activator_reference)}>"
            f"{activator_reference}"
        )

    return make_classified(adif + "<EOR>")


def test_import_new_qso(tmp_path):
    repository = make_repository(tmp_path)

    result = repository.import_qso(
        sample_qso(),
        source="Wavelog",
        source_record_id="123",
    )

    assert result.status == "imported"
    assert result.qso_id is not None

    with repository.database.session() as connection:
        qso_count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

        source_count = connection.execute(
            "SELECT COUNT(*) FROM qso_sources"
        ).fetchone()[0]

        reference_count = connection.execute(
            "SELECT COUNT(*) FROM award_references"
        ).fetchone()[0]

    assert qso_count == 1
    assert source_count == 1
    assert reference_count == 1


def test_reimport_same_source_record_is_ignored(tmp_path):
    repository = make_repository(tmp_path)
    classified = sample_qso()

    first = repository.import_qso(
        classified, "Wavelog", "123"
    )
    second = repository.import_qso(
        classified, "Wavelog", "123"
    )

    assert first.status == "imported"
    assert second.status == "already_imported"
    assert second.qso_id == first.qso_id

    with repository.database.session() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert count == 1


def test_same_qso_from_another_source_is_matched(tmp_path):
    repository = make_repository(tmp_path)

    first = repository.import_qso(
        sample_qso(),
        source="Wavelog",
        source_record_id="123",
    )

    second = repository.import_qso(
        sample_qso(),
        source="ADIF",
        source_record_id="456",
    )

    assert first.status == "imported"
    assert second.status == "duplicate"
    assert second.qso_id == first.qso_id

    with repository.database.session() as connection:
        qso_count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

        source_count = connection.execute(
            "SELECT COUNT(*) FROM qso_sources"
        ).fetchone()[0]

    assert qso_count == 1
    assert source_count == 2


def test_duplicate_import_merges_missing_award_reference(tmp_path):
    repository = make_repository(tmp_path)

    first = repository.import_qso(
        sample_qso(),
        source="Wavelog",
        source_record_id="123",
    )

    second = repository.import_qso(
        sample_qso(activator_reference="VKFF-1234"),
        source="ADIF",
        source_record_id="456",
    )

    assert second.status == "duplicate"
    assert second.qso_id == first.qso_id

    with repository.database.session() as connection:
        row = connection.execute(
            """
            SELECT hunter_reference, activator_reference
            FROM award_references
            WHERE qso_id = ?
              AND award = 'WWFF'
            """,
            (first.qso_id,),
        ).fetchone()

    assert row["hunter_reference"] == "VKFF-6670"
    assert row["activator_reference"] == "VKFF-1234"


def test_conflicting_reference_does_not_change_database(tmp_path):
    repository = make_repository(tmp_path)

    first = repository.import_qso(
        sample_qso(),
        source="Wavelog",
        source_record_id="123",
    )

    second = repository.import_qso(
        sample_qso(reference="VKFF-1829"),
        source="ADIF",
        source_record_id="456",
    )

    assert first.status == "imported"
    assert second.status == "conflict"
    assert second.qso_id is None
    assert second.conflicts

    with repository.database.session() as connection:
        qso_count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

        source_count = connection.execute(
            "SELECT COUNT(*) FROM qso_sources"
        ).fetchone()[0]

        row = connection.execute(
            """
            SELECT hunter_reference
            FROM award_references
            WHERE qso_id = ?
              AND award = 'WWFF'
            """,
            (first.qso_id,),
        ).fetchone()

    assert qso_count == 1
    assert source_count == 1
    assert row["hunter_reference"] == "VKFF-6670"


def test_different_seconds_create_separate_qsos(tmp_path):
    repository = make_repository(tmp_path)

    first = repository.import_qso(
        sample_qso(time="082000"),
        source="Wavelog",
        source_record_id="123",
    )

    second = repository.import_qso(
        sample_qso(time="082045"),
        source="Wavelog",
        source_record_id="456",
    )

    assert first.status == "imported"
    assert second.status == "imported"
    assert first.qso_id != second.qso_id

    with repository.database.session() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert count == 2
    
def test_ambiguous_minute_only_import_requires_review(tmp_path):
    repository = make_repository(tmp_path)

    first = repository.import_qso(
        sample_qso(time="082000"),
        source="Wavelog",
        source_record_id="123",
    )

    second = repository.import_qso(
        sample_qso(time="082045"),
        source="Wavelog",
        source_record_id="456",
    )

    ambiguous = repository.import_qso(
        sample_qso(time="0820"),
        source="ADIF",
        source_record_id="789",
    )

    assert first.status == "imported"
    assert second.status == "imported"
    assert ambiguous.status == "conflict"
    assert ambiguous.qso_id is None

    with repository.database.session() as connection:
        qso_count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

        source_count = connection.execute(
            "SELECT COUNT(*) FROM qso_sources"
        ).fetchone()[0]

    assert qso_count == 2
    assert source_count == 2   

def test_seconds_disambiguate_same_minute_contacts(tmp_path):
    repository = make_repository(tmp_path)

    first = repository.import_qso(
        sample_qso(time="082000"),
        source="Wavelog",
        source_record_id="123",
    )

    second = repository.import_qso(
        sample_qso(time="082045"),
        source="Wavelog",
        source_record_id="456",
    )

    matched = repository.import_qso(
        sample_qso(time="082045"),
        source="ADIF",
        source_record_id="789",
    )

    assert first.status == "imported"
    assert second.status == "imported"
    assert matched.status == "duplicate"
    assert matched.qso_id == second.qso_id
    assert matched.qso_id != first.qso_id

    with repository.database.session() as connection:
        qso_count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert qso_count == 2     