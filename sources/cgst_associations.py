SOURCE_URL = "https://cgstjaipur.gov.in/Attachments/82c5b61c-cd42-4ff8-b2e6-77d096049835.pdf"

DATA = [
    {
        "business_name": "Bhiwadi Manufacturers Association",
        "owner_name": "Surendar Chauhan",
        "phone": "9811036212",
        "address": "S-56, BMA House, RIICO Industrial Area, Bhiwadi",
        "locality": "Bhiwadi",
        "district": "Alwar",
        "email": "Gg_chauhan@hotmail.com",
    },
    {
        "business_name": "Federation of Indian Export Organizations",
        "owner_name": "Bhupinder Singh, Rajasthan Head",
        "phone": "9982818529",
        "address": "303, 3rd Floor, Suryodaya Apartments, F-72, Subhash Marg, C-Scheme, Jaipur",
        "locality": "C-Scheme",
        "district": "Jaipur",
        "email": "rajasthan@fieo.org; bhupindersingh@fieo.org",
    },
    {
        "business_name": "FICCI Jaipur",
        "owner_name": "Atul Sharma, Rajasthan Head",
        "phone": "9783805900",
        "address": "202, Rajputana Tower, A-27-B, Shanti Path, Tilak Nagar, Jaipur",
        "locality": "Tilak Nagar",
        "district": "Jaipur",
        "email": "Atul.sharma@ficci.com",
    },
    {
        "business_name": "Rajasthan Chamber of Commerce and Industry",
        "owner_name": "Dr. K.L. Jain, President",
        "phone": "9928882880",
        "address": "Chamber Bhawan, M.I. Road, Jaipur",
        "locality": "M.I. Road",
        "district": "Jaipur",
        "email": "info@rajchamber.com",
    },
    {
        "business_name": "Federation of Rajasthan Trade and Industries (FORTI)",
        "owner_name": "Suresh Agarwal, President",
        "phone": "9214007205",
        "address": "A-7, 2nd Floor, Ganpati Enclave, Civil Lines, Ajmer Road, Jaipur",
        "locality": "Civil Lines",
        "district": "Jaipur",
        "email": "fortiindia@gmail.com",
    },
    {
        "business_name": "Rajasthan Steel Chamber",
        "owner_name": "S.R. Agarwal, Secretary",
        "phone": "9829111122",
        "address": "B-234, Road No. 9, VKI Area, Jaipur",
        "locality": "VKI Area",
        "district": "Jaipur",
        "email": "rajasthansteelchamber@gmail.com; director@mangalaispat.com",
    },
    {
        "business_name": "Rajasthan Textile Mills Association",
        "owner_name": "S.N. Modani, President",
        "phone": "9829045422",
        "address": "B-1, Bharat Mata Path, Navlakha Apartment, C-Scheme, Jaipur",
        "locality": "C-Scheme",
        "district": "Jaipur",
        "email": "rajrtma@gmail.com; snmodani@sangamgroup.com",
    },
]

def search_cgst_associations():
    records = []

    for item in DATA:
        mobile = item["phone"]

        if len(mobile) != 10 or not mobile.isdigit() or mobile[0] not in "6789":
            continue

        records.append({
            "business_name": item["business_name"],
            "owner_name": item["owner_name"],
            "phone": mobile,
            "phones": mobile,
            "emails": item["email"],
            "category": "Trade Association Contact",
            "address": item["address"],
            "locality": item["locality"],
            "district": item["district"],
            "source": "CGST Jaipur Official Trade Association List",
            "source_url": SOURCE_URL,
            "website": "",
            "status": "pending",
            "notes": "Representative contact from published CGST Jaipur list. Verify before outreach."
        })

    return records, []
