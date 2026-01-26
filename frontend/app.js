// Replace with your actual API Gateway URL
const API_URL = 'https://YOUR_API_ID.execute-api.us-east-2.amazonaws.com/prod';

/**
 * 1. REGISTER (Assign ID)
 * This triggers when the user hits the "Submit/Join" button.
 * It first gets their location, then sends it to the Lambda POST route.
 */
document.getElementById('submitBtn').addEventListener('click', async () => {
    const btn = document.getElementById('submitBtn');
    btn.innerText = "Processing...";
    btn.disabled = true;

    try {
        // Step A: Get location data from ipapi (Free, no key required)
        const geoRes = await fetch('https://ipapi.co/json/');
        const geoData = await geoRes.json();

        // Step B: Send to your Lambda
        const res = await fetch(API_URL, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                city: geoData.city || "Unknown",
                state: geoData.region || "Unknown" // Sent as 'state' to match Lambda logic
            })
        });

        const data = await res.json();

        // Step C: Display the newly generated ID
        document.getElementById('newId').innerText = data.id;
        document.getElementById('registerResult').classList.remove('hidden');
        btn.innerText = "Joined Successfully!";

    } catch (error) {
        console.error("Registration Error:", error);
        alert("Failed to join sequence. Check console for details.");
        btn.innerText = "Get My ID";
        btn.disabled = false;
    }
});

/**
 * 2. FETCH (Lookup ID)
 * This triggers when the user enters an ID and hits "Fetch Data".
 * It uses the GET route with a query parameter.
 */
document.getElementById('fetchBtn').addEventListener('click', async () => {
    const idToFind = document.getElementById('lookupId').value;
    const fetchResultDiv = document.getElementById('fetchResult');
    
    if (!idToFind) return alert("Please enter an ID number!");

    try {
        // Hits the Lambda GET logic: ?id=XYZ
        const res = await fetch(`${API_URL}?id=${idToFind}`);
        
        if (res.status === 404) {
            alert("This ID does not exist in our records.");
            return;
        }

        const data = await res.json();

        // Update the UI with data returned from MySQL
        document.getElementById('resLoc').innerText = `${data.city}, ${data.region}`;
        document.getElementById('resIp').innerText = data.ip;
        
        // Show the result card
        fetchResultDiv.classList.remove('hidden');

    } catch (error) {
        console.error("Fetch Error:", error);
        alert("Error retrieving data. Is your API Gateway URL correct?");
    }
});
