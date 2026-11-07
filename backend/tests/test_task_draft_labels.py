"""Agent task-origin/status projection; no provider access or stored-data edits."""
import copy

import pytest

from app import features


@pytest.mark.parametrize("accepted,rejected,status", [(2, 0, "READY"), (1, 2, "PARTIAL"),
                                                     (0, 2, "FALLBACK"), (0, 0, "EMPTY")])
def test_public_status_uses_only_bounded_task_outcomes(accepted, rejected, status):
    proposal = {"id": "draft", "summaryStatus": "UNAVAILABLE", "aiDiagnostics": {
        "taskDraftsAccepted": accepted, "taskDraftsRejected": rejected,
        "taskDraftRejectionReasons": {"TASK_SOURCE": rejected}, "private": "private diagnostic detail"}}
    view = features.proposal_view(proposal)
    assert view["taskDraftStatus"] == status
    assert view["summaryStatus"] == "UNAVAILABLE"  # Task and summary outcomes are independent.
    assert "aiDiagnostics" not in view and "private" not in str(view)


@pytest.mark.parametrize("diagnostics", [None, {}, {"summaryReason": "TIMEOUT"},
    {"taskDraftsAccepted": "0", "taskDraftsRejected": 2},
    {"taskDraftsAccepted": True, "taskDraftsRejected": 0},
    {"taskDraftsAccepted": -1, "taskDraftsRejected": 2},
    {"taskDraftsAccepted": 13, "taskDraftsRejected": 0},
    {"taskDraftsAccepted": 10, "taskDraftsRejected": 10}])
def test_legacy_or_invalid_diagnostics_do_not_invent_an_ai_failure(diagnostics):
    assert "taskDraftStatus" not in features.proposal_view({"aiDiagnostics": diagnostics})


@pytest.mark.parametrize("task,method", [
    ({"draftMethod": "MODEL", "extractionMethod": "MODEL_EXTRACTED", "sourceCategory": "MODEL_TASK"}, "MODEL"),
    ({"extractionMethod": "MODEL_EXTRACTED", "sourceCategory": "REQUEST"}, "SOURCE"),
    ({"extractionMethod": "SOURCE_DATE_RECOVERY", "sourceCategory": "REQUEST"}, "SOURCE"),
    ({"sourceCategory": "REQUEST"}, None),
    ({"extractionMethod": "MODEL_EXTRACTED", "sourceCategory": "MODEL_TASK"}, None),
])
def test_origin_is_known_provenance_not_a_guess_from_missing_metadata(task, method):
    proposal = {"proposedUndatedTasks": [task]}
    original = copy.deepcopy(proposal)
    view = features.proposal_view(proposal)
    assert view["proposedUndatedTasks"][0].get("draftMethod") == method
    assert proposal == original


def test_client_supplied_public_status_cannot_override_server_outcome():
    proposal = {"taskDraftStatus": "READY", "aiDiagnostics": {"taskDraftsAccepted": 0, "taskDraftsRejected": 2}}
    assert features.proposal_view(proposal)["taskDraftStatus"] == "FALLBACK"
