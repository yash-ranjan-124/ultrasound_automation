from datetime import UTC
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from medvision.domain.entities import (
    FrameObservation,
    ImagingStudy,
    TrackingRun,
    TrackingSession,
)
from medvision.domain.enums import JobStatus, ObservationSource, StudyModality, StudyType
from medvision.domain.value_objects import BoundingBox
from medvision.infrastructure.persistence.models import (
    FrameObservationRecord,
    StudyRecord,
    TrackingRunRecord,
    TrackingSessionRecord,
)


def _aware_required(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _aware_optional(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return _aware_required(value)


class SqlAlchemyStudyRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save(self, study: ImagingStudy) -> None:
        with self._session_factory.begin() as session:
            record = session.get(StudyRecord, study.id)
            if record is None:
                record = StudyRecord(id=study.id)
                session.add(record)
            record.filename = study.filename
            record.study_type = study.study_type.value
            record.modality = study.modality.value
            record.storage_key = study.storage_key
            record.created_at = study.created_at
            record.study_metadata = study.metadata

    def get_by_id(self, study_id: UUID) -> ImagingStudy | None:
        with self._session_factory() as session:
            record = session.get(StudyRecord, study_id)
            return self._to_entity(record) if record is not None else None

    def list(self) -> list[ImagingStudy]:
        with self._session_factory() as session:
            records = session.scalars(
                select(StudyRecord).order_by(StudyRecord.created_at.desc(), StudyRecord.id)
            )
            return [self._to_entity(record) for record in records]

    def delete(self, study_id: UUID) -> None:
        with self._session_factory.begin() as session:
            record = session.get(StudyRecord, study_id)
            if record is not None:
                session.delete(record)

    @staticmethod
    def _to_entity(record: StudyRecord) -> ImagingStudy:
        return ImagingStudy(
            id=record.id,
            filename=record.filename,
            study_type=StudyType(record.study_type),
            modality=StudyModality(record.modality),
            storage_key=record.storage_key,
            created_at=_aware_required(record.created_at),
            metadata=record.study_metadata,
        )


class SqlAlchemyTrackingSessionRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save(self, tracking_session: TrackingSession) -> None:
        with self._session_factory.begin() as db:
            record = db.get(TrackingSessionRecord, tracking_session.id)
            if record is None:
                record = TrackingSessionRecord(id=tracking_session.id)
                db.add(record)
            record.study_id = tracking_session.study_id
            record.created_at = tracking_session.created_at

    def get_by_id(self, session_id: UUID) -> TrackingSession | None:
        with self._session_factory() as db:
            record = db.get(TrackingSessionRecord, session_id)
            return self._to_entity(record) if record is not None else None

    def list_by_study(self, study_id: UUID) -> list[TrackingSession]:
        with self._session_factory() as db:
            records = db.scalars(
                select(TrackingSessionRecord)
                .where(TrackingSessionRecord.study_id == study_id)
                .order_by(TrackingSessionRecord.created_at, TrackingSessionRecord.id)
            )
            return [self._to_entity(record) for record in records]

    @staticmethod
    def _to_entity(record: TrackingSessionRecord) -> TrackingSession:
        return TrackingSession(
            id=record.id,
            study_id=record.study_id,
            created_at=_aware_required(record.created_at),
        )


class SqlAlchemyTrackingRunRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save(self, run: TrackingRun) -> None:
        with self._session_factory.begin() as db:
            record = db.get(TrackingRunRecord, run.id)
            if record is None:
                record = TrackingRunRecord(id=run.id)
                db.add(record)
            record.session_id = run.session_id
            record.tracker_name = run.tracker_name
            record.start_frame = run.start_frame
            record.status = run.status.value
            record.created_at = run.created_at
            record.completed_at = run.completed_at
            record.error_message = run.error_message

            db.execute(
                delete(FrameObservationRecord).where(
                    FrameObservationRecord.run_id == run.id
                )
            )
            db.add_all(
                [
                    FrameObservationRecord(
                        run_id=run.id,
                        frame_number=observation.frame_number,
                        x=observation.bounding_box.x,
                        y=observation.bounding_box.y,
                        width=observation.bounding_box.width,
                        height=observation.bounding_box.height,
                        source=observation.source.value,
                        confidence=observation.confidence,
                    )
                    for observation in run.observations
                ]
            )

    def get_by_id(self, run_id: UUID) -> TrackingRun | None:
        with self._session_factory() as db:
            record = db.get(TrackingRunRecord, run_id)
            if record is None:
                return None
            return self._to_entity(db, record)

    def list_by_session(self, session_id: UUID) -> list[TrackingRun]:
        with self._session_factory() as db:
            records = db.scalars(
                select(TrackingRunRecord)
                .where(TrackingRunRecord.session_id == session_id)
                .order_by(TrackingRunRecord.created_at, TrackingRunRecord.id)
            )
            return [self._to_entity(db, record) for record in records]

    @staticmethod
    def _to_entity(db: Session, record: TrackingRunRecord) -> TrackingRun:
        observation_records = db.scalars(
            select(FrameObservationRecord)
            .where(FrameObservationRecord.run_id == record.id)
            .order_by(FrameObservationRecord.frame_number)
        )
        observations = tuple(
            FrameObservation(
                frame_number=item.frame_number,
                bounding_box=BoundingBox(
                    item.x,
                    item.y,
                    item.width,
                    item.height,
                ),
                source=ObservationSource(item.source),
                confidence=item.confidence,
            )
            for item in observation_records
        )
        return TrackingRun(
            id=record.id,
            session_id=record.session_id,
            tracker_name=record.tracker_name,
            start_frame=record.start_frame,
            status=JobStatus(record.status),
            observations=observations,
            created_at=_aware_required(record.created_at),
            completed_at=_aware_optional(record.completed_at),
            error_message=record.error_message,
        )
