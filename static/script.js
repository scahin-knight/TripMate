
// ==================================
// TRIPMATE AI - FRONTEND LOGIC
// ==================================

let currentThreadId =
    localStorage.getItem("travel_thread_id") || null;

let latestAnswerMarkdown = "";


// ==================================
// QUICK PROMPTS
// ==================================

function setPrompt(text) {

    const input = document.getElementById("userInput");

    input.value = text;

    input.focus();
}


// ==================================
// LOADING STATE
// ==================================

function setLoading(isLoading) {

    const sendBtn = document.getElementById("sendBtn");

    const btnText = document.getElementById("btnText");

    const btnLoader = document.getElementById("btnLoader");

    const btnArrow = document.getElementById("btnArrow");

    const loadingSection =
        document.getElementById("loadingSection");

    sendBtn.disabled = isLoading;

    if (isLoading) {

        btnText.textContent = "Generating";

        btnText.classList.remove("hidden");

        btnLoader.classList.remove("hidden");

        btnArrow.classList.add("hidden");

        loadingSection.classList.remove("hidden");

    } else {

        btnText.textContent = "Generate plan";

        btnLoader.classList.add("hidden");

        btnArrow.classList.remove("hidden");

        loadingSection.classList.add("hidden");

    }
}


// ==================================
// ERROR HANDLING
// ==================================

function showError(message) {

    const errorBox = document.getElementById("errorBox");

    errorBox.textContent = message;

    errorBox.classList.remove("hidden");

    errorBox.scrollIntoView({
        behavior: "smooth",
        block: "center"
    });
}


function hideError() {

    const errorBox = document.getElementById("errorBox");

    errorBox.classList.add("hidden");

    errorBox.textContent = "";
}


// ==================================
// DISPLAY RESULTS
// ==================================

function showResult(answer, threadId) {

    latestAnswerMarkdown = answer;

    const resultSection =
        document.getElementById("resultSection");

    const resultBox =
        document.getElementById("resultBox");

    const threadInfo =
        document.getElementById("threadInfo");


    // Render Markdown safely

    if (
        typeof marked !== "undefined" &&
        typeof DOMPurify !== "undefined"
    ) {

        const rawHTML = marked.parse(answer);

        resultBox.innerHTML =
            DOMPurify.sanitize(rawHTML);

    } else {

        resultBox.textContent = answer;

    }


    threadInfo.textContent = "Conversation ID: " + threadId;

    resultSection.classList.remove("hidden");

    resultSection.scrollIntoView({

        behavior: "smooth",

        block: "start"

    });

}


// ==================================
// SEND MESSAGE TO FASTAPI
// ==================================

async function sendMessage() {

    hideError();

    const input = document.getElementById("userInput");

    const message = input.value.trim();


    if (!message) {

        showError("Please enter your travel request first.");

        input.focus();

        return;

    }


    setLoading(true);


    try {

        const response = await fetch("/api/travel", {

            method: "POST",

            headers: {

                "Content-Type": "application/json"

            },

            body: JSON.stringify({

                message: message,

                thread_id: currentThreadId

            })

        });


        let data;

        try {

            data = await response.json();

        } catch {

            throw new Error("Invalid response received from server.");

        }


        if (!response.ok || !data.success) {

            throw new Error(

                data.detail || data.error || "Unable to generate your travel plan."

            );

        }


        if (!data.answer || !data.thread_id) {

            throw new Error("The server returned incomplete travel data.");

        }


        // Save conversation ID

        currentThreadId = data.thread_id;

        localStorage.setItem(

            "travel_thread_id",

            currentThreadId

        );


        // Display AI response

        showResult(

            data.answer,

            data.thread_id

        );


        // Clear input after success

        input.value = "";


    } catch (error) {

        console.error("Travel API Error:", error);

        showError(error.message || "Something went wrong.");

    } finally {

        setLoading(false);

    }

}


// ==================================
// COPY RESULT
// ==================================

async function copyResult() {

    if (!latestAnswerMarkdown) {

        showError("No travel plan available to copy.");

        return;

    }


    try {

        await navigator.clipboard.writeText(latestAnswerMarkdown);

        const copyBtn = document.querySelector(".copy-btn");

        const oldText = copyBtn.textContent;

        copyBtn.textContent = "Copied!";

        setTimeout(() => {

            copyBtn.textContent = oldText;

        }, 1500);


    } catch (error) {

        showError("Could not copy the travel plan.");

    }

}


// ==================================
// DOWNLOAD PDF
// ==================================

function downloadPDF() {

    const pdfContent =
        document.getElementById("pdfContent");


    if (!latestAnswerMarkdown || !pdfContent) {

        showError("No travel plan available to download.");

        return;

    }


    if (typeof html2pdf === "undefined") {

        showError("PDF library could not be loaded.");

        return;

    }


    const downloadBtn =
        document.querySelector(".download-btn");

    const oldText = downloadBtn.textContent;


    downloadBtn.textContent = "Preparing...";

    downloadBtn.disabled = true;


    const options = {

        margin: [12, 12, 12, 12],

        filename: "TripMate-AI-Travel-Plan.pdf",

        image: {

            type: "jpeg",

            quality: 0.98

        },

        html2canvas: {

            scale: 2,

            useCORS: true,

            backgroundColor: "#ffffff"

        },

        jsPDF: {

            unit: "mm",

            format: "a4",

            orientation: "portrait"

        },

        pagebreak: {

            mode: ["css", "legacy"]

        }

    };


    html2pdf()

        .set(options)

        .from(pdfContent)

        .save()

        .then(() => {

            downloadBtn.textContent = oldText;

            downloadBtn.disabled = false;

        })

        .catch((error) => {

            console.error(error);

            showError("Could not generate the PDF.");

            downloadBtn.textContent = oldText;

            downloadBtn.disabled = false;

        });

}


// ==================================
// KEYBOARD SHORTCUT
// ==================================

document.addEventListener("keydown", function(event) {

    if (event.ctrlKey && event.key === "Enter") {

        event.preventDefault();

        sendMessage();

    }

});


// ==================================
// INITIALIZATION
// ==================================

document.addEventListener("DOMContentLoaded", function() {

    const input = document.getElementById("userInput");

    input.focus();

});
