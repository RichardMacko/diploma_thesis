from __future__ import annotations

import pathlib
import shutil

import pytest

from anyio import CancelScope, TemporaryDirectory, get_cancelled_exc_class
from anyio.lowlevel import checkpoint

pytestmark = pytest.mark.anyio


async def _create() -> tuple[TemporaryDirectory[str], pathlib.Path]:
    td: TemporaryDirectory[str] = TemporaryDirectory()
    path = pathlib.Path(await td.__aenter__())
    (path / "file.txt").write_text("data", encoding="utf-8")
    assert path.exists(), "precondition failed: temporary directory was not created"
    return td, path


class TestTemporaryDirectoryCleanupCancellation:
    @pytest.mark.timeout(30)
    async def test_cleanup_when_already_cancelled_removes_directory(self) -> None:
        td, path = await _create()
        try:
            with CancelScope() as scope:
                scope.cancel()
                # The cancellation exception is absorbed by the scope if cleanup()
                # raises it; either way the filesystem invariant must hold.
                await td.cleanup()

            assert not path.exists(), (
                "resource-released violated: cleanup() in an already-cancelled "
                "scope left the temporary directory on disk"
            )
        finally:
            shutil.rmtree(path, ignore_errors=True)

    @pytest.mark.timeout(30)
    async def test_aexit_when_already_cancelled_removes_directory_control(self) -> None:
        td, path = await _create()
        try:
            with CancelScope() as scope:
                scope.cancel()
                await td.__aexit__(None, None, None)

            assert not path.exists(), (
                "control failed: __aexit__ in an already-cancelled scope "
                "left the temporary directory on disk"
            )
        finally:
            shutil.rmtree(path, ignore_errors=True)

    @pytest.mark.timeout(30)
    async def test_cleanup_has_same_filesystem_effect_as_context_manager_exit(
        self,
    ) -> None:
        # Context manager path (reference behaviour)
        with CancelScope() as scope_cm:
            async with TemporaryDirectory() as cm_name:
                cm_path = pathlib.Path(cm_name)
                scope_cm.cancel()

        # Explicit cleanup() path under identical cancellation conditions
        td, cleanup_path = await _create()
        try:
            with CancelScope() as scope_cleanup:
                scope_cleanup.cancel()
                await td.cleanup()

            cm_removed = not cm_path.exists()
            cleanup_removed = not cleanup_path.exists()
            assert cm_removed, "reference behaviour broken: context manager leaked directory"
            assert cleanup_removed == cm_removed, (
                "equivalence violated: cleanup() and leaving 'async with "
                "TemporaryDirectory()' differ in filesystem effect under "
                f"cancellation (context manager removed={cm_removed}, "
                f"cleanup() removed={cleanup_removed})"
            )
        finally:
            shutil.rmtree(cm_path, ignore_errors=True)
            shutil.rmtree(cleanup_path, ignore_errors=True)

    @pytest.mark.timeout(30)
    async def test_cleanup_when_already_cancelled_still_propagates_cancellation(
        self,
    ) -> None:
        td, path = await _create()
        completed = False
        try:
            with CancelScope() as scope:
                scope.cancel()
                await td.cleanup()
                # Whether or not cleanup() itself raised, the next checkpoint in
                # the cancelled scope must not complete normally.
                await checkpoint()
                completed = True

            assert not completed, (
                "cancellation-propagated violated: code after cleanup() ran to "
                "completion inside a cancelled scope"
            )
            assert scope.cancelled_caught, (
                "cancellation-propagated violated: the cancellation was swallowed "
                "and never delivered to the cancelled scope"
            )
        finally:
            shutil.rmtree(path, ignore_errors=True)

    @pytest.mark.timeout(30)
    async def test_cleanup_when_already_cancelled_raises_cancellation_itself(
        self,
    ) -> None:
        # cleanup() itself (not a later checkpoint) must deliver the pending
        # cancellation to the caller, after having removed the directory.
        td, path = await _create()
        try:
            with CancelScope() as scope:
                scope.cancel()
                with pytest.raises(get_cancelled_exc_class()):
                    await td.cleanup()
                # No further awaits here: the scope exit absorbs the cancellation.

            assert not path.exists(), (
                "resource-released violated: cleanup() raised cancellation but "
                "left the temporary directory on disk"
            )
        finally:
            shutil.rmtree(path, ignore_errors=True)

    @pytest.mark.timeout(30)
    async def test_cleanup_without_cancellation_removes_directory(self) -> None:
        td, path = await _create()
        try:
            await td.cleanup()
            assert not path.exists(), (
                "regression: cleanup() on a non-cancelled scope left the "
                "temporary directory on disk"
            )
        finally:
            shutil.rmtree(path, ignore_errors=True)

    @pytest.mark.timeout(15)
    async def test_cleanup_in_cancelled_scope_does_not_hang(self) -> None:
        # no-hang invariant: bounded by pytest-timeout; reaching the assertion
        # below means cleanup() returned (or raised) promptly.
        td, path = await _create()
        finished = False
        try:
            with CancelScope() as scope:
                scope.cancel()
                try:
                    await td.cleanup()
                finally:
                    finished = True
            assert finished, "no-hang violated: cleanup() did not return"
        finally:
            shutil.rmtree(path, ignore_errors=True)