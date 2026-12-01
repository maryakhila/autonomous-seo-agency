
"""Free business discovery using OpenStreetMap."""

import time
import requests

PHOTON_URL = "https://photon.komoot.io/api/"

# Free Overpass API servers (automatic fallback)
OVERPASS_SERVERS = [
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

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
        timeout=25,
    )

    response.raise_for_status()
    data = response.json()

    features = data.get("features", [])

    if not features:
        raise ValueError("Location not found. Check city and country.")

    feature = features[0]
    properties = feature.get("properties", {})
    extent = properties.get("extent")

    if extent and len(extent) == 4:
        west, south, east, north = extent
    else:
        coordinates = feature["geometry"]["coordinates"]
        longitude, latitude = coordinates

        south = latitude - 0.03
        north = latitude + 0.03
        west = longitude - 0.03
        east = longitude + 0.03

    south, north = sorted([float(south), float(north)])
    west, east = sorted([float(west), float(east)])

    # Avoid excessively large search areas
    if north - south > 0.5 or east - west > 0.5:
        coordinates = feature["geometry"]["coordinates"]
        longitude, latitude = coordinates

        south = latitude - 0.03
        north = latitude + 0.03
        west = longitude - 0.03
        east = longitude + 0.03

    return {
        "south": south,
        "north": north,
        "west": west,
        "east": east,
    }


def search_overpass(query):
    """Try multiple free Overpass servers."""

    errors = []

    for server in OVERPASS_SERVERS:
        try:
            response = requests.post(
                server,
                data={"data": query},
                headers=HEADERS,
                timeout=(15, 75),
            )

            if response.status_code == 429:
                errors.append(f"{server}: Rate limited (429)")
                time.sleep(3)
                continue

            response.raise_for_status()

            data = response.json()

            return data.get("elements", [])

        except requests.exceptions.RequestException as exc:
            errors.append(f"{server}: {str(exc)}")

        except ValueError as exc:
            errors.append(f"{server}: Invalid response: {str(exc)}")

        time.sleep(2)

    raise RuntimeError(
        "All OpenStreetMap search servers failed:\n"
        + "\n".join(errors)
    )


def discover_businesses(city, country, niche="Any", max_results=30):
    """Discover named businesses using OpenStreetMap."""

    if not city or not city.strip():
        raise ValueError("City is required.")

    if not country or not country.strip():
        raise ValueError("Country is required.")

    max_results = max(1, min(int(max_results), 50))

    area = find_location(city.strip(), country.strip())

    south = area["south"]
    north = area["north"]
    west = area["west"]
    east = area["east"]

    # Build a smaller, more efficient Overpass query
    tag_queries = "\n".join(
        f'nwr["name"]["{tag}"]'
        f'({south},{west},{north},{east});'
        for tag in BUSINESS_TAGS
    )

    query = f"""
    [out:json][timeout:60];
    (
        {tag_queries}
    );
    out center {max_results};
    """

    elements = search_overpass(query)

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
            or tags.get("url")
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
