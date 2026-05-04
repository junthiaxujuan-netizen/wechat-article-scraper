from __future__ import annotations

from pathlib import Path

from wechat_scraper.resume import ResumeManager


def test_init_new_state(tmp_path):
    mgr = ResumeManager(tmp_path)
    assert mgr._state["version"] == 1
    assert mgr._state["article_ids"] == []
    assert mgr._state["is_complete"] is False
    assert mgr.is_resumable() is False


def test_init_for_account(tmp_path):
    mgr = ResumeManager(tmp_path)
    mgr.init_for_account("MzTest123")
    assert mgr._state["biz"] == "MzTest123"
    assert mgr.state_file.exists()


def test_update_after_list_fetch(tmp_path):
    mgr = ResumeManager(tmp_path)
    mgr.init_for_account("MzTest")
    mgr.update_after_list_fetch(["aid1", "aid2", "aid3"])

    assert mgr._state["total_fetched"] == 3
    assert len(mgr.get_remaining_ids()) == 3


def test_mark_completed(tmp_path):
    mgr = ResumeManager(tmp_path)
    mgr.init_for_account("MzTest")
    mgr.update_after_list_fetch(["aid1", "aid2", "aid3"])

    mgr.mark_completed("aid1")
    mgr.mark_completed("aid2")

    remaining = mgr.get_remaining_ids()
    assert remaining == ["aid3"]
    assert mgr._state["completed_ids"] == ["aid1", "aid2"]


def test_mark_failed(tmp_path):
    mgr = ResumeManager(tmp_path)
    mgr.init_for_account("MzTest")
    mgr.update_after_list_fetch(["aid1", "aid2"])

    mgr.mark_failed("aid1")
    remaining = mgr.get_remaining_ids()
    assert remaining == ["aid2"]


def test_mark_failed_then_completed(tmp_path):
    mgr = ResumeManager(tmp_path)
    mgr.init_for_account("MzTest")
    mgr.update_after_list_fetch(["aid1", "aid2"])

    mgr.mark_failed("aid1")
    assert "aid1" in mgr._state["failed_ids"]

    mgr.mark_completed("aid1")
    assert "aid1" not in mgr._state["failed_ids"]
    assert "aid1" in mgr._state["completed_ids"]


def test_is_resumable(tmp_path):
    mgr = ResumeManager(tmp_path)
    mgr.init_for_account("MzTest")
    assert mgr.is_resumable() is False

    mgr.update_after_list_fetch(["aid1", "aid2"])
    assert mgr.is_resumable() is True

    mgr.mark_completed("aid1")
    mgr.mark_completed("aid2")
    assert mgr.is_resumable() is False


def test_mark_complete(tmp_path):
    mgr = ResumeManager(tmp_path)
    mgr.init_for_account("MzTest")
    mgr.update_after_list_fetch(["aid1"])
    mgr.mark_completed("aid1")
    mgr.mark_complete()

    assert mgr._state["is_complete"] is True


def test_resume_from_saved_state(tmp_path):
    mgr1 = ResumeManager(tmp_path)
    mgr1.init_for_account("MzTest")
    mgr1.update_after_list_fetch(["aid1", "aid2"])
    mgr1.mark_completed("aid1")

    # 创建新的 mgr 模拟重新运行
    mgr2 = ResumeManager(tmp_path)
    assert mgr2.is_resumable() is True
    remaining = mgr2.get_remaining_ids()
    assert remaining == ["aid2"]


def test_get_stats(tmp_path):
    mgr = ResumeManager(tmp_path)
    mgr.init_for_account("MzTest")
    mgr.update_after_list_fetch(["aid1", "aid2", "aid3"])
    mgr.mark_completed("aid1")
    mgr.mark_failed("aid2")

    stats = mgr.get_stats()
    assert stats["total"] == 3
    assert stats["completed"] == 1
    assert stats["failed"] == 1
    assert stats["remaining"] == 1
    assert stats["is_complete"] is False
