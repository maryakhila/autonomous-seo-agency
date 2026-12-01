
"""Free business discovery using OpenStreetMap."""

import requests

PHOTON_URL = "https://photon.komoot.io/api/"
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
    """Find a location bounding box using Photon."""

    response = requests.get(
        PHOTON_URL,
        params={
            "q": f"{city}, {country}",
            "limit": 1,
        },
        headers=HEADERS,
        timeout=20,
    )
    response.raise_for_status()

    try:
        data = response.json()
    except ValueError:
        raise RuntimeError(
            f"Location API error. HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )

    features = data.get("features", [])

    if not features:
        raise ValueError("Location not found.")

    feature = features[0]
    properties = feature.get("properties", {})
    extent = properties.get("extent")

    if extent and len(extent) == 4:
        west, south, east, north = extent
    else:
        coordinates = feature["geometry"]["coordinates"]
        longitude, latitude = coordinates

        # Fallback area around the location
        south = latitude - 0.05
        north = latitude + 0.05
        west = longitude - 0.05
        east = longitude + 0.05

    # Normalize coordinate order
    south, north = sorted([float(south), float(north)])
    west, east = sorted([float(west), float(east)])

    return {
        "south": south,
        "north": north,
        "west": west,
        "east": east,
    }


def discover_businesses(city, country, niche="Any", max_results=30):
    """Discover named businesses using OpenStreetMap."""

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
    out center;
    """

    response = requests.post(
        OVERPASS_URL,
        data={"data": query},
        headers=HEADERS,
        timeout=45,
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Overpass API error {response.status_code}: "
            f"{response.text[:1000]}"
        )

    try:
        elements = response.json().get("elements", [])
    except ValueError:
        raise RuntimeError(
            f"Business search API error. HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )

    businesses = []
    seen = set()

    niche_filter = (niche or "Any").strip().lower()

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
            str(part) for part in address_parts if part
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
