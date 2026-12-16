"""Kipps adapter. Live sends require an approved, event-specific template."""

import json
import os
import re
from datetime import datetime, timedelta, timezone

import httpx

CONTACTS = "/api/v1/contacts/contacts/"
WA = "/integrations/external/whatsapp/"


def digits(phone):
    return re.sub(r"\D", "", phone)


def international_number(value):
    """Allow one optional plus sign and an international number, never arbitrary text."""
    value = value.strip() if isinstance(value, str) else ""
    return (
        value.removeprefix("+") if re.fullmatch(r"\+?[1-9][0-9]{9,14}", value) else ""
    )


def enabled_numbers():
    return {
        phone
        for raw in os.getenv("TEST_NUMBERS", "").split(",")
        if (phone := international_number(raw))
    }


def message_reference(response):
    """Use explicit message identifiers only. Accepting a request proves no delivery."""
    for data in (response, response.get("data")):
        if isinstance(data, dict):
            value = data.get("message_id") or data.get("wamid")
            if isinstance(value, str) and 0 < len(value) <= 500:
                return value
    return None


class Kipps:
    def __init__(self, key, transport=None):
        if not key:
            raise ValueError("Missing KIPPS_API_KEY")
        self.client = httpx.Client(
            base_url="https://backend.kipps.ai",
            timeout=8,
            headers={"Authorization": "Api-Key " + key},
            transport=transport,
        )

    def lookup(self, phone):
        response = (
            self.client.get(CONTACTS, params={"search": digits(phone)})
            .raise_for_status()
            .json()
        )
        return next(
            (
                x
                for x in response["results"]
                if digits(x["phone_number"]) == digits(phone)
            ),
            None,
        )

    def save(self, phone, fields):
        record = self.lookup(phone)
        if record:
            merged = {**(record.get("custom_fields") or {}), **fields}
            return self.client.patch(
                CONTACTS + str(record["id"]) + "/", json={"custom_fields": merged}
            ).raise_for_status()
        return self.client.post(
            CONTACTS,
            json={"phone_number": phone, "source": "WHATSAPP", "custom_fields": fields},
        ).raise_for_status()

    def send(self, phone, kind, context):
        templates = json.loads(os.environ["KIPPS_TEMPLATES"])
        spec = templates.get(kind + "." + context["language"], templates.get(kind))
        if not spec:
            raise ValueError("Template missing")
        if "visit_time" in spec["fields"]:
            ist = timezone(timedelta(hours=5, minutes=30))
            visit_time = datetime.fromtimestamp(context["at"], ist).strftime(
                "%d %b %Y, %I:%M %p IST"
            )
            context = {**context, "visit_time": visit_time}
        data = {
            "agent_uuid": os.environ["KIPPS_AGENT_UUID"],
            "to": phone,
            "template_name": spec["name"],
            "parameters": [str(context[x]) for x in spec["fields"]],
        }
        response = (
            self.client.post(WA + "send-template/", json=data).raise_for_status().json()
        )
        if response.get("success") is False or response.get("error"):
            raise ValueError("Template rejected")
        return response


def preflight(k, agent_id, templates):
    """Read-only capability probe. Return counts and flags, never identifiers."""
    errors = {}

    def probe(label, path, expected, params=None):
        try:
            response = k.client.get(path, params=params)
            if not response.is_success:
                errors[label + "_error"] = f"HTTP {response.status_code}"
                if label == "template" and response.status_code == 400:
                    error = response.json()
                    if isinstance(error, dict) and error.get("error") in (
                        "No WhatsApp number linked to this agent.",
                        "WhatsApp integration not found.",
                    ):
                        errors["template_error"] = error["error"]
                return None
            data = response.json()
            if not isinstance(data, expected):
                raise ValueError("Unexpected response")
            return data
        except (httpx.HTTPError, ValueError) as exc:
            errors.setdefault(label + "_error", type(exc).__name__)
            return None

    agents = probe("agent", WA + "agents/", list)
    contact = probe(
        "contacts", CONTACTS, dict, {"search": "gharsathi-probe", "page_size": 1}
    )
    inventory = probe("template", WA + "templates/", list, {"agent_uuid": agent_id})
    names = {
        t.get("name") for t in inventory or [] if isinstance(t, dict) and t.get("name")
    }
    return {
        "configured_agent_visible": any(
            isinstance(a, dict) and a.get("id") == agent_id for a in agents or []
        ),
        "contacts_readable": isinstance((contact or {}).get("results"), list),
        "templates_visible": len(names) if inventory is not None else None,
        "configured_templates_missing": sum(
            t.get("name") not in names for t in templates.values()
        )
        if inventory is not None
        else None,
        **errors,
    }


def main():
    from dotenv import load_dotenv

    load_dotenv()
    missing = [
        name
        for name in ("KIPPS_API_KEY", "KIPPS_AGENT_UUID", "TEST_NUMBERS")
        if not os.getenv(name)
    ]
    if missing:
        raise SystemExit("Live checks pending. Missing " + ", ".join(missing))
    k = Kipps(os.environ["KIPPS_API_KEY"])
    try:
        templates = json.loads(os.getenv("KIPPS_TEMPLATES", "{}"))
        if not isinstance(templates, dict) or not all(
            isinstance(t, dict) for t in templates.values()
        ):
            raise ValueError("Invalid template settings")
        results = preflight(k, os.environ["KIPPS_AGENT_UUID"], templates)
        numbers = enabled_numbers()
        providers = json.loads(os.getenv("PROVIDERS", "[]"))
        provider_phones = {
            international_number(p.get("phone"))
            for p in providers
            if isinstance(p, dict)
        } - {""}
        results["test_numbers_enabled"] = len(numbers)
        results["providers_enabled"] = len(numbers & provider_phones)
        results["customer_enabled"] = bool(numbers - provider_phones)
        results["missing_default_templates"] = len(
            {
                "offer",
                "confirmation",
                "reminder",
                "alternatives",
                "followup",
                "cancellation",
            }
            - templates.keys()
        )
        print(json.dumps(results, indent=2))
        if (
            not (results["configured_agent_visible"] and results["contacts_readable"])
            or results["templates_visible"] is None
            or not results["customer_enabled"]
            or not results["providers_enabled"]
            or results["configured_templates_missing"]
            or results["missing_default_templates"]
        ):
            raise SystemExit(
                "Live workflow pending. Check WhatsApp Settings, templates and test participants."
            )
    except (ValueError, KeyError, TypeError, httpx.HTTPError) as err:
        raise SystemExit("Read-only preflight failed. " + type(err).__name__) from None
    finally:
        k.client.close()


if __name__ == "__main__":
    main()
