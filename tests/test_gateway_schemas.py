import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas" / "model_gateway"


class GatewaySchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schemas = {
            path.name.removesuffix(".schema.json"): json.loads(path.read_text())
            for path in SCHEMA_DIR.glob("*.json")
        }

    def test_all_three_schemas_exist(self):
        self.assertEqual(
            set(self.schemas),
            {"chat-request", "chat-response", "error"}
        )

    def test_all_schemas_use_json_schema_2020_12(self):
        for schema in self.schemas.values():
            self.assertEqual(
                schema["$schema"],
                "https://json-schema.org/draft/2020-12/schema"
            )

    def test_chat_request_required_fields(self):
        schema = self.schemas["chat-request"]
        self.assertEqual(
            set(schema["required"]),
            {"model", "messages"}
        )
        self.assertEqual(
            set(schema["properties"]["messages"]["items"]["required"]),
            {"role", "content"}
        )

    def test_chat_message_roles(self):
        roles = self.schemas["chat-request"]["properties"][
            "messages"
        ]["items"]["properties"]["role"]["enum"]

        self.assertEqual(roles, ["system", "user", "assistant"])

    def test_chat_response_structure(self):
        schema = self.schemas["chat-response"]
        self.assertEqual(
            set(schema["required"]),
            {"id", "object", "model", "choices", "usage"}
        )
        self.assertEqual(
            schema["properties"]["object"]["const"],
            "chat.completion"
        )

    def test_error_codes_are_defined(self):
        codes = self.schemas["error"]["properties"]["error"][
            "properties"
        ]["code"]["enum"]

        self.assertIn("runtime_unavailable", codes)
        self.assertIn("unauthorized", codes)
        self.assertIn("internal_error", codes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
