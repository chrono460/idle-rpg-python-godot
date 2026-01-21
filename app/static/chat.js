document.addEventListener('DOMContentLoaded', () => {
    const historyTableBody = document.querySelector('#chat-table tbody');
    const refreshBtn = document.getElementById('refresh-btn');
    const sendForm = document.getElementById('send-chat-form');
    const formMessage = document.getElementById('form-message');
    const channelSelect = document.getElementById('channel-select');
    const recipientGroup = document.getElementById('recipient-group');
    const recipientInput = document.getElementById('recipient-input');

    // Load history on start
    fetchHistory();

    refreshBtn.addEventListener('click', fetchHistory);

    // UX: Ctrl+Enter to submit form
    sendForm.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
            e.preventDefault();
            // Dispatch submit event to handle validation and submission
            sendForm.dispatchEvent(new Event('submit'));
        }
    });

    channelSelect.addEventListener('change', () => {
        if (channelSelect.value === 'DM') {
            recipientGroup.style.display = 'block';
            recipientInput.setAttribute('required', 'required');
        } else {
            recipientGroup.style.display = 'none';
            recipientInput.removeAttribute('required');
            recipientInput.value = '';
        }
    });

    sendForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const channel = channelSelect.value;
        const message = document.getElementById('message-input').value;
        const recipient_id = recipientInput.value;

        if (!message) return;
        if (channel === 'DM' && !recipient_id) return;

        try {
            const payload = {
                channel: channel,
                message: message
            };
            if (channel === 'DM') {
                payload.recipient_id = recipient_id;
            }

            const response = await fetch('/admin/chat/send', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(payload)
            });

            if (response.ok) {
                const result = await response.json();
                showMessage('Message sent successfully!', 'success');
                document.getElementById('message-input').value = '';
                fetchHistory(); // Refresh list
            } else {
                showMessage('Failed to send message: ' + response.statusText, 'error');
            }
        } catch (error) {
            console.error('Error sending message:', error);
            showMessage('Error sending message.', 'error');
        }
    });

    async function fetchHistory() {
        const originalBtnText = "Refresh";
        if (refreshBtn) {
            refreshBtn.disabled = true;
            refreshBtn.textContent = "Refreshing...";
        }

        let success = false;
        try {
            const response = await fetch('/admin/chat/history');
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            const data = await response.json();
            renderHistory(data.messages);
            success = true;
        } catch (error) {
            console.error('Error fetching history:', error);
            historyTableBody.innerHTML = '<tr><td colspan="5">Error loading history.</td></tr>';
        } finally {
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

    function renderHistory(messages) {
        historyTableBody.innerHTML = '';
        if (!messages || messages.length === 0) {
            historyTableBody.innerHTML = '<tr><td colspan="5">No messages found.</td></tr>';
            return;
        }

        messages.forEach(msg => {
            const row = document.createElement('tr');

            const timeCell = document.createElement('td');
            timeCell.textContent = new Date(msg.timestamp * 1000).toLocaleString();
            row.appendChild(timeCell);

            const senderCell = document.createElement('td');
            if (msg.sender_id !== 'SYSTEM') {
                senderCell.textContent = `${msg.sender_name} (${msg.sender_id})`;
                senderCell.style.cursor = 'pointer';
                senderCell.title = "Click to copy Sender ID";
                senderCell.onclick = function() {
                    const el = this;
                    navigator.clipboard.writeText(msg.sender_id).then(() => {
                        const originalTitle = el.title;
                        const originalText = el.textContent;
                        el.title = "Copied!";
                        el.textContent = "Copied!";
                        el.style.color = "#4CAF50";
                        setTimeout(() => {
                            el.title = originalTitle;
                            el.textContent = originalText;
                            el.style.color = "";
                        }, 1000);
                    });
                };
            } else {
                senderCell.textContent = msg.sender_name;
            }
            row.appendChild(senderCell);

            const channelCell = document.createElement('td');
            channelCell.textContent = msg.channel;
            // Color code
            if (msg.channel === 'GLOBAL') channelCell.style.color = 'gray';
            if (msg.channel === 'SECT') channelCell.style.color = 'green';
            if (msg.channel === 'DM') channelCell.style.color = 'purple';
            if (msg.channel === 'SYSTEM') channelCell.style.color = '#B8860B'; // DarkGoldenRod
            if (msg.channel === 'BATTLE') channelCell.style.color = 'red';
            row.appendChild(channelCell);

            const toCell = document.createElement('td');
            if (msg.recipient_id) {
                toCell.textContent = msg.recipient_id;
                toCell.style.cursor = 'pointer';
                toCell.title = "Click to copy Recipient ID";
                toCell.onclick = function() {
                    const el = this;
                    navigator.clipboard.writeText(msg.recipient_id).then(() => {
                        const originalTitle = el.title;
                        const originalText = el.textContent;
                        el.title = "Copied!";
                        el.textContent = "Copied!";
                        el.style.color = "#4CAF50";
                        setTimeout(() => {
                            el.title = originalTitle;
                            el.textContent = originalText;
                            el.style.color = "";
                        }, 1000);
                    });
                };
            } else {
                toCell.textContent = '-';
            }
            row.appendChild(toCell);

            const msgCell = document.createElement('td');
            msgCell.textContent = msg.message;
            row.appendChild(msgCell);

            historyTableBody.appendChild(row);
        });
    }

    function showMessage(text, type) {
        formMessage.textContent = text;
        formMessage.className = `message ${type}`;
        setTimeout(() => {
            formMessage.textContent = '';
            formMessage.className = 'message';
        }, 3000);
    }
});
