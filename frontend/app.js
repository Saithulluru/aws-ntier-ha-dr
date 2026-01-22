const apiUrl = "https://i4ecbn2sef.execute-api.us-east-2.amazonaws.com/prod/checkin";

const btn = document.getElementById('check-in-btn');
const statusText = document.getElementById('status-text');
const locText = document.getElementById('location-text');

// 1. Get Location immediately when page loads
async function getLocation() {
    try {
        const response = await fetch('http://ip-api.com/json/');
        const data = await response.json();
        locText.innerText = `Location: ${data.city}, ${data.regionName}`;
    } catch (error) {
        locText.innerText = "Location: Unknown (Browser Blocked HTTP)";
    }
}
getLocation();

// 2. Handle the Button Click
btn.addEventListener('click', async () => {
    statusText.innerText = "Connecting to Cloud...";

    try {
        const response = await fetch(apiUrl, { method: 'POST' });
        const data = await response.json();

  // Update the screen text
// We replaced ${data.message} with the actual word "Success!"
statusText.innerHTML = `<span style="color:green; font-weight:bold;">Success!</span> <br> (Visitor #${data.visitor_count})`;
    
} catch (error) {
        statusText.innerText = "Error connecting to API";
        console.error(error);
    }
});
