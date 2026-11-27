import os
import stat
from pathlib import Path

import pytest

from ownpast.security import load_or_create_token, token_file


@pytest.mark.skipif(os.name == "nt", reason="file modes are POSIX")
def test_the_admin_token_is_written_owner_only_from_its_first_byte(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(os, "chmod", lambda *args, **kwargs: None)

    load_or_create_token(tmp_path)

    assert stat.S_IMODE(token_file(tmp_path).stat().st_mode) == 0o600
