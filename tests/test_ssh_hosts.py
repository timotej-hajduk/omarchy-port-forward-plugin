import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ssh_hosts import configured_hosts


class ConfiguredHostsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name) / "config"

    def test_literal_aliases_preserve_spelling(self):
        self.config.write_text(
            '  hOsT = Prod prod "office" prod !excluded *.wild node? -option # comment\n'
            '  HostName internal.example\n'
            'Match host matched-only\n'
            '  ProxyCommand unused\n'
            'Host *\n'
            'Host "unfinished\n'
            'Host 2001:db8::1\n'
        )
        self.assertEqual(configured_hosts(self.config), ["2001:db8::1", "office", "Prod", "prod"])

    def test_exclusions_apply_only_to_their_host_line(self):
        self.config.write_text(
            "Host main old lab-a lab-b !old !lab-?\n"
            "Host lab-b\n"
            "Host node[1] node1 !node[1]\n"
        )
        self.assertEqual(configured_hosts(self.config), ["lab-b", "main", "node1"])

    def test_includes_globs_and_cycles(self):
        ssh_dir = self.config.parent
        parts = ssh_dir / "config.d"
        parts.mkdir()
        extra = ssh_dir / "more #hosts"
        extra.write_text("Host mirror\nInclude config\n")
        (parts / "01.conf").write_text('Include "more #hosts" hosts#1\nHost build\n')
        (ssh_dir / "hosts#1").write_text("Host stage # unused '\"\n")
        (parts / "02.conf").symlink_to(extra)
        os.mkfifo(parts / "pipe.conf")
        (parts / "unreferenced").write_text("Host hidden\n")
        self.config.write_text(f'Include=config.d/*.conf "{extra}" missing\nHost build\n')
        self.assertEqual(configured_hosts(self.config), ["build", "mirror", "stage"])

    def test_direct_include_also_referenced_at_depth_limit(self):
        ssh_dir = self.config.parent
        self.config.write_text("Include level-1 common\n")
        for depth in range(1, 16):
            child = f"level-{depth + 1}" if depth < 15 else "common"
            (ssh_dir / f"level-{depth}").write_text(f"Include {child}\n")
        (ssh_dir / "common").write_text("Include leaf\n")
        (ssh_dir / "leaf").write_text("Host reachable\n")
        self.assertEqual(configured_hosts(self.config), ["reachable"])

    def test_includes_with_escaped_quotes_and_spaces(self):
        (self.config.parent / "team's hosts").write_text("Host alpha\n")
        (self.config.parent / "lab hosts").write_text("Host beta\n")
        self.config.write_text(r"""Include 'team\'s hosts' lab\ hosts""" + "\n")
        self.assertEqual(configured_hosts(self.config), ["alpha", "beta"])

    def test_only_braced_environment_variables_expand_in_includes(self):
        ssh_dir = self.config.parent
        (ssh_dir / "$PICKER_GROUP.conf").write_text("Host literal\n")
        (ssh_dir / "work.conf").write_text("Host expanded\n")
        (ssh_dir / "${PICKER_MISSING}.conf").write_text("Host wrong\n")
        with patch.dict(os.environ, {"PICKER_GROUP": "work"}, clear=True):
            self.config.write_text("Include $PICKER_GROUP.conf ${PICKER_MISSING}.conf\n")
            self.assertEqual(configured_hosts(self.config), ["literal"])
            self.config.write_text("Include ${PICKER_GROUP}.conf\n")
            self.assertEqual(configured_hosts(self.config), ["expanded"])

    def test_missing_and_wildcard_only_config(self):
        self.assertEqual(configured_hosts(self.config), [])
        self.config.write_text("Host * !exception *.example\n")
        self.assertEqual(configured_hosts(self.config), [])
