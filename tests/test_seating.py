import unittest
from unittest.mock import patch

from apps.classroom import seating


class SeatingSyncTests(unittest.TestCase):
    def sync(self, selected_class_id, data=None):
        classes = [{"id": 1, "name": "1반"}, {"id": 2, "name": "2반"}]
        with (
            patch.object(seating, "_is_host", return_value=True),
            patch.object(seating, "get_db", return_value=object()),
            patch.object(seating, "_class_list", return_value=classes),
            patch.object(
                seating,
                "_class_data",
                side_effect=lambda db, class_id: {"id": class_id},
            ),
            patch.object(
                seating.lobby,
                "get_selected_class_id",
                return_value=selected_class_id,
            ),
        ):
            return seating.on_seating_sync(data)

    def test_sync_defaults_to_currently_selected_class(self):
        result = self.sync(2)

        self.assertEqual(result["class"], {"id": 2})

    def test_explicit_class_selection_overrides_current_class(self):
        result = self.sync(2, {"class_id": 1})

        self.assertEqual(result["class"], {"id": 1})


if __name__ == "__main__":
    unittest.main()
