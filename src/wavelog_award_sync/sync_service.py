
from datetime import date, timedelta

from .awards import classify_awards
from .models import ClassifiedQSO, QSO
from .wavelog import WavelogClient


class SyncService:
    """Retrieve QSO records from Wavelog without storing them locally."""

    def __init__(self, wavelog_client: WavelogClient):
        self.wavelog_client = wavelog_client

    def sync(
        self,
        days: int = 7,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[ClassifiedQSO]:
        """
        Retrieve Wavelog QSOs within a date range.

        Defaults to today and the preceding six calendar days.
        QSO records remain in memory and are not stored in SQLite.
        """

        if days < 1:
            raise ValueError("days must be at least 1.")

        if start_date is None and end_date is None:
            end_date = date.today()
            start_date = end_date - timedelta(days=days - 1)

        if start_date and end_date and start_date > end_date:
            raise ValueError("start_date must not be after end_date.")

        contacts = self.wavelog_client.get_contacts()

        qsos = []

        for contact in contacts:
            qso_date = str(contact.get("qso_date") or "")[:10]

            try:
                contact_date = date.fromisoformat(qso_date)
            except ValueError:
                continue

            if start_date and contact_date < start_date:
                continue

            if end_date and contact_date > end_date:
                continue

            qso = QSO(
                wavelog_id=contact["id"],
                fields=contact,
            )

            qsos.append(classify_awards(qso))

        return qsos
