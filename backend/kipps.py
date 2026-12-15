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
    agents = k.client.get(WA + "agents/").raise_for_status().json()
    contact = (
        k.client.get(CONTACTS, params={"search": "gharsathi-probe", "page_size": 1})
        .raise_for_status()
        .json()
    )
    names = {
        t["name"]
        for t in k.client.get(WA + "templates/", params={"agent_uuid": agent_id})
        .raise_for_status()
        .json()
    }
    return {
        "configured_agent_visible": any(a["id"] == agent_id for a in agents),
        "contacts_readable": isinstance(contact.get("results"), list),
        "templates_visible": len(names),
        "configured_templates_missing": sum(
            t.get("name") not in names for t in templates.values()
        ),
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
        results = preflight(k, os.environ["KIPPS_AGENT_UUID"], templates)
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
            or results["configured_templates_missing"]
            or results["missing_default_templates"]
        ):
            raise SystemExit(
                "Review agent, Contacts and template mappings in the workspace."
            )
    except (ValueError, KeyError, TypeError, httpx.HTTPError) as err:
        raise SystemExit("Read-only preflight failed. " + type(err).__name__) from None
    finally:
        k.client.close()


if __name__ == "__main__":
    main()
