"""Regression tests for the project's coverage exclusions."""

from __future__ import annotations

import coverage


def test_coverage_excludes_only_standalone_pass_statements(tmp_path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text(
        "def user_passes_test(predicate):\n"
        "    return lambda view: view\n"
        "\n"
        "password = None\n"
        "@user_passes_test(lambda user: user.is_authenticated)\n"
        "def protected_view(user):\n"
        "    if user.is_authenticated:\n"
        "        return password\n"
        "    return None\n"
        "\n"
        "def typed_values() -> tuple[str, ...]:\n"
        "    return ('synthetic',)\n"
        "\n"
        "class Placeholder:\n"
        "    def method(self):\n"
        "        ...\n"
        "\n"
        "def intentionally_unimplemented():\n"
        "    pass\n",
        encoding="utf-8",
    )

    cov = coverage.Coverage(
        config_file="pyproject.toml",
        source=[str(tmp_path)],
        data_file=None,
        branch=True,
    )
    _, statements, excluded, _, _ = cov.analysis2(str(sample))
    source_lines = sample.read_text(encoding="utf-8").splitlines()
    pass_line = source_lines.index("    pass") + 1
    password_line = source_lines.index("password = None") + 1
    decorator_line = source_lines.index("@user_passes_test(lambda user: user.is_authenticated)") + 1
    typed_body_line = source_lines.index("    return ('synthetic',)") + 1
    placeholder_line = source_lines.index("        ...") + 1

    assert pass_line in excluded
    assert source_lines.index("        return password") + 1 in statements
    assert password_line in statements
    assert decorator_line in statements
    assert typed_body_line in statements
    assert placeholder_line in excluded
    assert password_line not in excluded
    assert decorator_line not in excluded
    assert typed_body_line not in excluded
