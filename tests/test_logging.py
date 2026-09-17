import logging
import re

import core.logging_setup as logging_setup


def test_run_writes_utc_log_file_with_module(tmp_path, monkeypatch, capsys):
    settings = dict(logging_setup.LOG_CONFIG)
    settings["dir"] = str(tmp_path)
    monkeypatch.setattr(logging_setup, "LOG_CONFIG", settings)
    monkeypatch.setattr(logging_setup, "_configured", False)
    root = logging.getLogger()
    saved_handlers = list(root.handlers)
    try:
        def main():
            logging.getLogger("analysis.example").info("Decision : WAIT")
            logging.getLogger("analysis.example").info("=" * 20)

        logging_setup.run_main(main, "example")
        for handler in root.handlers:
            handler.flush()
    finally:
        for handler in list(root.handlers):
            root.removeHandler(handler)
            handler.close()
        for handler in saved_handlers:
            root.addHandler(handler)

    assert "Decision : WAIT" in capsys.readouterr().out
    files = list(tmp_path.glob("trading-ai_*.log"))
    assert len(files) == 1
    lines = files[0].read_text().splitlines()
    pattern = r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z \| INFO +\| run=[0-9a-f]{8} \| analysis\.example \| Decision : WAIT$"
    assert any(re.match(pattern, line) for line in lines)
    assert not any(line.endswith("| " + "=" * 20) for line in lines)   # rulers stay out of the file
    assert any("start example" in line for line in lines)
