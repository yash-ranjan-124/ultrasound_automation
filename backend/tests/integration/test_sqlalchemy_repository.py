from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from medvision.domain.entities import (
    FrameObservation,
    ImagingStudy,
    TrackingRun,
    TrackingSession,
)
from medvision.domain.enums import (
    JobStatus,
    ObservationSource,
    StudyModality,
    StudyType,
)
from medvision.domain.value_objects import BoundingBox
from medvision.infrastructure.persistence import (
    Base,
    SqlAlchemyStudyRepository,
    SqlAlchemyTrackingRunRepository,
    SqlAlchemyTrackingSessionRepository,
    normalize_database_url,
)


def repositories_for(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'studies.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, class_=Session)
    return (
        SqlAlchemyStudyRepository(factory),
        SqlAlchemyTrackingSessionRepository(factory),
        SqlAlchemyTrackingRunRepository(factory),
    )


def repository_for(tmp_path) -> SqlAlchemyStudyRepository:
    return repositories_for(tmp_path)[0]


def make_study() -> ImagingStudy:
    return ImagingStudy(
        id=uuid4(),
        filename="synthetic.nii.gz",
        study_type=StudyType.NIFTI,
        modality=StudyModality.MRI,
        storage_key="studies/generated/source.nii.gz",
        created_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        metadata={"shape": [2, 3, 4], "voxel_spacing": [1.0, 1.0, 2.0]},
    )


def test_sqlalchemy_repository_round_trips_records_across_instances(tmp_path) -> None:
    repository = repository_for(tmp_path)
    study = make_study()
    repository.save(study)

    second_repository = repository_for(tmp_path)
    assert second_repository.get_by_id(study.id) == study
    assert second_repository.list() == [study]


def test_sqlalchemy_repository_updates_and_deletes_records(tmp_path) -> None:
    repository = repository_for(tmp_path)
    study = make_study()
    repository.save(study)
    updated = ImagingStudy(
        id=study.id,
        filename=study.filename,
        study_type=study.study_type,
        modality=StudyModality.CT,
        storage_key=study.storage_key,
        created_at=study.created_at,
        metadata={"shape": [4, 4, 4]},
    )

    repository.save(updated)
    assert repository.get_by_id(study.id) == updated
    repository.delete(study.id)
    repository.delete(study.id)
    assert repository.get_by_id(study.id) is None
    assert repository.list() == []


def test_tracking_repositories_round_trip_session_run_and_observations(tmp_path) -> None:
    studies, sessions, runs = repositories_for(tmp_path)
    study = ImagingStudy(
        id=uuid4(),
        filename="synthetic.avi",
        study_type=StudyType.VIDEO,
        modality=StudyModality.ULTRASOUND,
        storage_key="studies/video/source.avi",
        created_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        metadata={"frame_count": 3},
    )
    studies.save(study)

    tracking_session = TrackingSession(
        id=uuid4(),
        study_id=study.id,
        created_at=datetime(2026, 1, 2, 3, 5, 0, tzinfo=UTC),
    )
    sessions.save(tracking_session)

    run = TrackingRun(
        id=uuid4(),
        session_id=tracking_session.id,
        tracker_name="CSRT",
        start_frame=0,
        status=JobStatus.COMPLETED,
        observations=(
            FrameObservation(
                frame_number=0,
                bounding_box=BoundingBox(0.1, 0.1, 0.2, 0.2),
                source=ObservationSource.MANUAL_INITIALIZATION,
            ),
            FrameObservation(
                frame_number=1,
                bounding_box=BoundingBox(0.12, 0.1, 0.2, 0.2),
                source=ObservationSource.AUTO_TRACKED,
            ),
        ),
        created_at=datetime(2026, 1, 2, 3, 5, 1, tzinfo=UTC),
        completed_at=datetime(2026, 1, 2, 3, 5, 2, tzinfo=UTC),
    )
    runs.save(run)

    assert sessions.get_by_id(tracking_session.id) == tracking_session
    assert sessions.list_by_study(study.id) == [tracking_session]
    assert runs.get_by_id(run.id) == run
    assert runs.list_by_session(tracking_session.id) == [run]


def test_tracking_run_save_replaces_snapshot_observations_transactionally(tmp_path) -> None:
    studies, sessions, runs = repositories_for(tmp_path)
    study = ImagingStudy(
        id=uuid4(),
        filename="synthetic.avi",
        study_type=StudyType.VIDEO,
        modality=StudyModality.ULTRASOUND,
        storage_key="studies/video/source.avi",
        created_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        metadata={},
    )
    studies.save(study)
    tracking_session = TrackingSession(
        id=uuid4(),
        study_id=study.id,
        created_at=datetime(2026, 1, 2, 3, 5, 0, tzinfo=UTC),
    )
    sessions.save(tracking_session)

    initial = TrackingRun(
        id=uuid4(),
        session_id=tracking_session.id,
        tracker_name="KCF",
        start_frame=0,
        status=JobStatus.RUNNING,
        observations=(),
        created_at=datetime(2026, 1, 2, 3, 5, 1, tzinfo=UTC),
    )
    runs.save(initial)

    completed = replace(
        initial,
        status=JobStatus.COMPLETED,
        observations=(
            FrameObservation(
                frame_number=0,
                bounding_box=BoundingBox(0.1, 0.1, 0.2, 0.2),
                source=ObservationSource.MANUAL_INITIALIZATION,
            ),
            FrameObservation(
                frame_number=1,
                bounding_box=BoundingBox(0.15, 0.1, 0.2, 0.2),
                source=ObservationSource.AUTO_TRACKED,
            ),
        ),
        completed_at=datetime(2026, 1, 2, 3, 5, 3, tzinfo=UTC),
    )
    runs.save(completed)
    assert runs.get_by_id(initial.id) == completed

    failed = replace(
        completed,
        status=JobStatus.FAILED,
        observations=(completed.observations[0],),
        error_message="manual test failure",
    )
    runs.save(failed)

    persisted = runs.get_by_id(initial.id)
    assert persisted == failed
    assert persisted is not None
    assert [item.frame_number for item in persisted.observations] == [0]


def test_database_url_uses_psycopg_without_exposing_password() -> None:
    url = normalize_database_url("postgresql://medvision:example-password@localhost/medvision")

    assert url.drivername == "postgresql+psycopg"
    assert url.render_as_string(hide_password=True) == (
        "postgresql+psycopg://medvision:***@localhost/medvision"
    )
