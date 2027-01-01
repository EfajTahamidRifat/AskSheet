import pytest


@pytest.fixture()
def ces_manager(tmp_path: str):
    from asksheet.ces import code_execution_service_factory

    return code_execution_service_factory(tmp_path)
