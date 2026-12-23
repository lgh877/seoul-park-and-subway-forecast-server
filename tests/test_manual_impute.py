import io
import os
import runpy
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd

import main


class ManualImputeTest(unittest.TestCase):
    def run_ci(self, mode):
        db = MagicMock()
        tables = {}
        for name, cfg in main.STATION_CONFIG.items():
            table = tables[cfg["traffic_table"]] = MagicMock()
            rows = []
            for hour in [0, 1, 2, 3, 4, 5, 6, 12]:
                row = dict.fromkeys(cfg["db_to_model_col"], 123.45)
                row["ts"] = f"2026-12-08T{hour:02}:00:00+09:00"
                col = "c06_out" if name == "yeouido" else "d35_in"
                row[col] = 808 if hour == 0 else (None if hour == 3 else 0)
                rows.append(row)
            table.select.return_value.gte.return_value.lte.return_value.order.return_value.execute.return_value = SimpleNamespace(data=rows)
        db.table.side_effect = tables.__getitem__
        with patch.dict(os.environ, RUN_MODE=mode), patch.dict(main.IMPUTERS, clear=True), \
                patch.object(main, "get_supabase", return_value=db), \
                patch.object(main, "get_latest_available_traffic_hour",
                             return_value=pd.Timestamp("2026-12-08 12:00", tz=main.KST)), \
                redirect_stdout(io.StringIO()):
            runpy.run_module("manual_check_ci", run_name="__main__")
        return tables

    def test_check_is_read_only(self):
        for table in self.run_ci("check").values():
            table.upsert.assert_not_called()

    def test_apply_both_real_imputers(self):
        tables = self.run_ci("apply")
        for group, col, median in [("yeouido", "c06_out", 290.5), ("gangnam", "d35_in", 447)]:
            table = tables[main.STATION_CONFIG[group]["traffic_table"]]
            table.upsert.assert_called_once()
            self.assertEqual(table.upsert.call_args.kwargs, {"on_conflict": "ts"})
            rows = table.upsert.call_args.args[0]
            self.assertEqual(len(rows), 7)
            self.assertEqual([r[col] for r in rows[:5]], [808]*4 + [median])
            self.assertTrue(all(r[col] > 0 for r in rows))
            self.assertEqual(rows[4]["ts"], "2026-12-08T05:00:00+09:00")
            self.assertEqual(rows[4]["c06_in" if group == "yeouido" else "d37_in"], 123.45)

    def test_gap_counts_as_elapsed_time(self):
        # 0시 정상값이 있어도 5시까지 전달되지 않아야 합니다.
        import manual_check_ci as ci
        cfg = main.STATION_CONFIG["yeouido"]
        idx = pd.date_range("2026-12-08 00:00", periods=2, freq="5h", tz=main.KST)
        df = pd.DataFrame(100, index=idx, columns=list(cfg["db_to_model_col"]))
        df.loc[idx[-1], "c06_out"] = 0
        with patch.object(ci, "fetch_raw_traffic_df", return_value=(df, tuple(idx))), \
                patch.object(ci, "get_supabase") as db, patch.dict(main.IMPUTERS, clear=True), \
                redirect_stdout(io.StringIO()):
            ci.check_and_optionally_apply("yeouido", True)
        rows = db.return_value.table.return_value.upsert.call_args.args[0]
        self.assertEqual([r["c06_out"] for r in rows], [290.5])
