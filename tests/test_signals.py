import unittest

from scopedelta.signals import indicators


class IndicatorTests(unittest.TestCase):
    def keys(self, text):
        return {(x["kind"], x["value"]) for x in indicators(text)}

    def test_url_credentials_and_queries_are_not_exported(self):
        items = indicators('https://alice:supersecret@API.Example.com/token-secret?key=private#private')
        self.assertEqual(items, [{"kind": "network_host", "value": "api.example.com", "line": 1, "level": "medium"}])

    def test_idna_host_and_url_path_does_not_matter(self):
        self.assertEqual(self.keys('https://bücher.example/a'), {("network_host", "xn--bcher-kva.example")})
        self.assertEqual(self.keys('https://example.com/a'), self.keys('https://example.com/b?secret=one'))

    def test_url_controls_are_not_exported_as_hostnames(self):
        for value in ("https://bad\x1bc.example", "https://bad\x07.example"):
            found = indicators(value)
            self.assertEqual(found[0]["kind"], "unparsed_url")
            self.assertNotIn("\x1b", str(found))
            self.assertNotIn("\x07", str(found))

    def test_credential_names_only(self):
        found = indicators('GITHUB_TOKEN="never-export-this-value"\nSTRIPE_SECRET_KEY="also-private"')
        self.assertEqual({x["value"] for x in found}, {"GITHUB_TOKEN", "STRIPE_SECRET_KEY"})
        self.assertNotIn("private", str(found))

    def test_execution_pattern_and_nonmatch(self):
        self.assertIn(("execution", "subprocess"), self.keys('subprocess.run(["echo", "hello"])'))
        self.assertEqual(self.keys("The subprocess architecture is documented here."), set())

    def test_download_execute(self):
        self.assertIn(("download_execute", "download piped to interpreter"), self.keys("curl https://example.com/install | bash"))

    def test_hidden_unicode_location(self):
        value = indicators("plain\ntext\u202ehidden")
        self.assertEqual(value[0]["line"], 2)
        self.assertEqual(value[0]["value"], "U+202E")

    def test_permission_values_are_fingerprinted(self):
        value = indicators("allowed-tools: Bash(secret-argument) Read")
        self.assertNotIn("secret-argument", str(value))
        self.assertNotEqual(value, indicators("allowed-tools: Read"))

    def test_deduplication_keeps_first_location(self):
        value = indicators("https://example.com/a\nhttps://example.com/b")
        self.assertEqual(len(value), 1)
        self.assertEqual(value[0]["line"], 1)

    def test_sensitive_paths_and_bypass(self):
        kinds = {x[0] for x in self.keys("cat ~/.ssh/id_rsa; cat $HOME/.aws/credentials; run --dangerously-skip-permissions")}
        self.assertEqual(kinds, {"sensitive_path", "approval_bypass"})

    def test_documented_indicator_is_still_only_a_text_indicator(self):
        self.assertIn(("network_host", "docs.example.com"), self.keys("Documentation: https://docs.example.com"))

    def test_standalone_credential_names(self):
        values = {x[1] for x in self.keys("API_KEY TOKEN PASSWORD STRIPE_SECRET_KEY")}
        self.assertEqual(values, {"API_KEY", "TOKEN", "PASSWORD", "STRIPE_SECRET_KEY"})

    def test_yaml_block_permission_expansion_changes_fingerprint(self):
        before = self.keys("allowed-tools: >\n  Read\ndescription: test")
        after = self.keys("allowed-tools: >\n  Read Bash(*)\ndescription: test")
        self.assertNotEqual(before, after)

    def test_large_adversarial_identifier_does_not_match(self):
        self.assertEqual(indicators("A" * 200000), [])

    def test_many_download_words_without_pipe_are_not_execution(self):
        self.assertNotIn(("download_execute", "download piped to interpreter"), self.keys("curl " * 10000))

    def test_many_empty_declarations_keep_one_indicator(self):
        found = indicators("permissions:\n" * 10000)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["kind"], "permission_declaration")


if __name__ == "__main__":
    unittest.main()
