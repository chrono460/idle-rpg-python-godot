const API_BASE = ""; // Relative to root

document.addEventListener("DOMContentLoaded", () => {
    fetchItems();
    fetchListings();

    document.getElementById("create-form").addEventListener("submit", handleCreate);
    document.getElementById("refresh-btn").addEventListener("click", fetchListings);

    // UX: Ctrl+Enter to submit form
    const createForm = document.getElementById("create-form");
    createForm.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
            e.preventDefault();
            createForm.dispatchEvent(new Event('submit'));
        }
    });
});

async function fetchItems() {
    const select = document.getElementById("item-select");
    try {
        const res = await fetch(`${API_BASE}/admin/items`);
        const data = await res.json();

        select.innerHTML = "";
        data.items.forEach(item => {
            const opt = document.createElement("option");
            opt.value = item.id;
            opt.textContent = `${item.name} (${item.id})`;
            select.appendChild(opt);
        });
    } catch (err) {
        console.error("Failed to fetch items:", err);
        select.innerHTML = "<option>Error loading items</option>";
    }
}

async function handleCreate(e) {
    e.preventDefault();
    const msgDiv = document.getElementById("form-message");
    const submitBtn = document.querySelector("#create-form button[type='submit']");
    const originalBtnText = "Create Listing";

    msgDiv.className = "message";
    msgDiv.textContent = "Creating...";

    submitBtn.disabled = true;
    submitBtn.textContent = "Creating...";

    const payload = {
        item_id: document.getElementById("item-select").value,
        count: parseInt(document.getElementById("count").value),
        price: parseInt(document.getElementById("price").value),
        duration_hours: parseInt(document.getElementById("duration").value),
        currency: document.getElementById("currency").value,
        is_bid: document.getElementById("is-bid").checked,
        is_blind: document.getElementById("is-blind").checked
    };

    let success = false;
    try {
        const res = await fetch(`${API_BASE}/admin/auction/create`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();

        if (data.success) {
            msgDiv.textContent = "Auction created successfully! ID: " + data.listing_id;
            msgDiv.classList.add("success");
            fetchListings(); // Refresh table
            success = true;
        } else {
            msgDiv.textContent = "Error: " + data.message;
            msgDiv.classList.add("error");
        }
    } catch (err) {
        msgDiv.textContent = "Network Error: " + err.message;
        msgDiv.classList.add("error");
    } finally {
        submitBtn.disabled = false;
        if (success) {
            submitBtn.textContent = "Created!";
            setTimeout(() => {
                if (submitBtn.textContent === "Created!") {
                    submitBtn.textContent = originalBtnText;
                }
            }, 2000);
        } else {
            submitBtn.textContent = originalBtnText;
        }
    }
}

function getRelativeTime(timestamp) {
    const now = Date.now();
    const diff = (timestamp * 1000) - now;

    if (diff <= 0) return "Expired";

    const hours = Math.floor(diff / (1000 * 60 * 60));
    const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));

    if (hours > 24) {
        const days = Math.floor(hours / 24);
        return `in ${days}d ${hours % 24}h`;
    } else if (hours > 0) {
        return `in ${hours}h ${minutes}m`;
    } else {
        return `in ${minutes}m`;
    }
}

async function fetchListings() {
    const table = document.getElementById("listings-table");
    const tbody = table.querySelector("tbody");
    const refreshBtn = document.getElementById("refresh-btn");

    tbody.innerHTML = "<tr><td colspan='9'>Loading...</td></tr>";
    table.setAttribute("aria-busy", "true");

    // UX: Feedback on button
    const originalBtnText = "Refresh";
    if (refreshBtn) {
        refreshBtn.disabled = true;
        refreshBtn.textContent = "Refreshing...";
    }

    let success = false;
    try {
        const res = await fetch(`${API_BASE}/admin/auctions`);
        const data = await res.json();

        tbody.innerHTML = "";
        if (data.listings.length === 0) {
            tbody.innerHTML = "<tr><td colspan='9'>No active listings.</td></tr>";
        } else {
            data.listings.forEach(l => {
                const tr = document.createElement("tr");
                const type = l.is_bid ? "Auction" : "Buy Now";
                const fullDate = new Date(l.expires_at * 1000).toLocaleString();
                const relativeTime = getRelativeTime(l.expires_at);

                const currencyLabel = l.currency === 'item_currency_spirit_stone' ? 'Spirit Stone' : 'Gold';

                tr.innerHTML = `
                <th scope="row" style="cursor: pointer;" title="Click to copy ID" onclick="
                    const id = '${l.listing_id}';
                    navigator.clipboard.writeText(id).then(() => {
                        const el = this;
                        const originalTitle = el.title;
                        el.title = 'Copied!';
                        // Visual feedback via text color
                        const originalColor = el.style.color;
                        el.style.color = '#4CAF50';
                        setTimeout(() => {
                            el.title = originalTitle;
                            el.style.color = originalColor;
                        }, 1000);
                    });
                ">${l.listing_id}</th>
                <td>${l.item_id}</td>
                <td>${l.item_count.toLocaleString()}</td>
                <td>${l.price.toLocaleString()}</td>
                <td>${currencyLabel}</td>
                <td>${l.current_bid.toLocaleString()}</td>
                <td>${type}</td>
                <td>${l.is_blind ? "Yes" : "No"}</td>
                <td title="${fullDate}">${relativeTime}</td>
            `;
                tbody.appendChild(tr);
            });
        }
        success = true;
    } catch (err) {
        console.error("Failed to fetch listings:", err);
        tbody.innerHTML = "<tr><td colspan='9'>Error loading listings.</td></tr>";
    } finally {
        table.setAttribute("aria-busy", "false");
        if (refreshBtn) {
            refreshBtn.disabled = false;
            if (success) {
                refreshBtn.textContent = "Updated!";
                setTimeout(() => {
                    if (refreshBtn.textContent === "Updated!") {
                        refreshBtn.textContent = originalBtnText;
                    }
                }, 2000);
            } else {
                refreshBtn.textContent = originalBtnText;
            }
        }
    }
}
