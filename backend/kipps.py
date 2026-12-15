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


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    if not os.getenv("KIPPS_API_KEY"):
        raise SystemExit("No API key. Live checks pending.")
    k = Kipps(os.getenv("KIPPS_API_KEY"))
    print(
        "Connected agents:", len(k.client.get(WA + "agents/").raise_for_status().json())
    )
    print(
        "Contact search available:",
        k.client.get(CONTACTS, params={"search": "gharsathi-probe", "page_size": 1})
        .raise_for_status()
        .is_success,
    )
    print(
        "Visible templates:",
        len(k.client.get(WA + "templates/").raise_for_status().json()),
    )
