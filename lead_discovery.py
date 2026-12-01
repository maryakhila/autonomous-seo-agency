
"""Free business discovery using OpenStreetMap."""

import requests

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

HEADERS = {
    "User-Agent": "PrivateSEOAgency/1.0 (business discovery)"
}

BUSINESS_TAGS = [
    "shop",
    "amenity",
    "office",
    "craft",
    "healthcare",
    "tourism",
    "leisure",
    "industrial",
    "beauty",
]


def find_location(city, country):
    """Find a location's bounding box."""

    response = requests.get(
        NOMINATIM_URL,
        params={
            "city": city,
            "country": country,
            "format": "jsonv2",
            "limit": 1,
        },
        headers=HEADERS,
        timeout=20,
    )
    response.raise_for_status()

    try:
        places = response.json()
    except ValueError:
        raise RuntimeError(
            f"Location API error. HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )

    if not places:
        raise ValueError("Location not found.")

    box = places[0]["boundingbox"]

    return {
        "south": float(box[0]),
        "north": float(box[1]),
        "west": float(box[2]),
        "east": float(box[3]),
    }


def discover_businesses(city, country, niche="Any", max_results=30):
    """Discover named businesses in a city using OpenStreetMap."""

    if not city.strip() or not country.strip():
        raise ValueError("City and country are required.")

    max_results = max(1, min(int(max_results), 50))

    area = find_location(city.strip(), country.strip())

    south = area["south"]
    north = area["north"]
    west = area["west"]
    east = area["east"]

    tag_queries = "\n".join(
        f'node["name"]["{tag}"]({south},{west},{north},{east});'
        f'way["name"]["{tag}"]({south},{west},{north},{east});'
        f'relation["name"]["{tag}"]({south},{west},{north},{east});'
        for tag in BUSINESS_TAGS
    )

    query = f"""
    [out:json][timeout:30];
    (
        {tag_queries}
    );
    out center tags;
    """

    response = requests.post(
        OVERPASS_URL,
        data={"data": query},
        headers=HEADERS,
        timeout=45,
    )
    response.raise_for_status()

    try:
        elements = response.json().get("elements", [])
    except ValueError:
        raise RuntimeError(
            f"Business search API error. HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )

    businesses = []
    seen = set()

    niche_filter = niche.strip().lower()

    for item in elements:
        tags = item.get("tags", {})
        name = tags.get("name", "").strip()

        if not name:
            continue

        searchable = " ".join(
            [name] + [str(value) for value in tags.values()]
        ).lower()

        if niche_filter not in ("", "any", "all"):
            if niche_filter not in searchable:
                continue

        website = (
            tags.get("website")
            or tags.get("contact:website")
            or ""
        )

        phone = (
            tags.get("phone")
            or tags.get("contact:phone")
            or ""
        )

        address_parts = [
            tags.get("addr:housenumber", ""),
            tags.get("addr:street", ""),
            tags.get("addr:city", city),
            tags.get("addr:country", country),
        ]

        address = ", ".join(
            part for part in address_parts if part
        )

        key = (name.lower(), website.lower())

        if key in seen:
            continue

        seen.add(key)

        businesses.append({
            "business_name": name,
            "website": website,
            "phone": phone,
            "city": tags.get("addr:city", city),
            "country": country,
            "address": address,
            "niche": niche,
            "source": "OpenStreetMap",
        })

        if len(businesses) >= max_results:
            break

    return businesses
