document.addEventListener("DOMContentLoaded", function () {
    document.getElementById("send-email-button").addEventListener("click", function () {
        let emailInput = document.getElementById("email-input");
        let emailAddress = emailInput.value;

        let mailFormat = /\S+@\S+\.\S+/;
        let inputError = document.getElementById("email-input-error");
        if (emailAddress.match(mailFormat)) {
            inputError.hidden = true;
        } else {
            inputError.hidden = false;
            let sendLinkModal = new bootstrap.Modal(document.getElementById("send-link"));
            sendLinkModal.hide();
            return false;
        }

        // Extract values from data attributes
        let emailDataDiv = document.getElementById("email-data");
        let postUrl = emailDataDiv.getAttribute("data-post-url");
        let csrfToken = emailDataDiv.getAttribute("data-csrf-token");
        sendLinkToReport(postUrl, csrfToken, emailAddress);
    });
});

function sendLinkToReport(postUrl, csrfToken, toAddress) {
    let reportUrl = window.location.href;

    let successMsg = document.getElementById("send-mail-success");
    let errorMsg = document.getElementById("send-mail-error");
    let msgModal = new bootstrap.Modal(document.getElementById("send-link-message"));

    fetch(postUrl, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken
        },
        body: JSON.stringify({ email: toAddress, link: reportUrl })
    })
    .then(response => {
        if (response.ok) {
            successMsg.hidden = false;
            errorMsg.hidden = true;
        } else {
            successMsg.hidden = true;
            errorMsg.hidden = false;
        }
        msgModal.show();
    })
    .catch(error => {
        console.error("Error:", error);
        successMsg.hidden = true;
        errorMsg.hidden = false;

        msgModal.show();
    });
}
