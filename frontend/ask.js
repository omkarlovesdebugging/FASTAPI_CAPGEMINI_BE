function setAskMessage(message, type = "") {
    const element = $("askMessage");

    element.textContent = message;
    element.className = `message ${type}`.trim();
}


async function askDocuments() {
    const question = $("questionInput").value.trim();
    const documentId = $("documentSelect").value;
    const topK = Number($("topK").value || 5);

    if (!question) {
        setAskMessage(
            "Enter a question before selecting Ask Question."
        );

        $("questionInput").focus();
        return;
    }

    const askButton = $("askBtn");

    askButton.disabled = true;
    askButton.textContent = "Generating answer...";

    setAskMessage(
        "Searching uploaded documents...",
        "info"
    );

    $("answerPanel").classList.add("hidden");
    $("answerBox").textContent = "";

    try {
        const requestBody = {
            question: question,
            top_k: topK,
            document_id: documentId || null,
        };

        const result = await api("/rag/ask", {
            method: "POST",
            body: JSON.stringify(requestBody),
        });

        $("answerBox").textContent =
            result.answer || "No answer was returned.";

        $("answerPanel").classList.remove("hidden");

        setAskMessage(
            "Answer generated successfully.",
            "success"
        );

        $("answerPanel").scrollIntoView({
            behavior: "smooth",
            block: "start",
        });
    } catch (error) {
        $("answerPanel").classList.add("hidden");

        setAskMessage(
            error.message || "Unable to generate an answer."
        );
    } finally {
        askButton.disabled = false;
        askButton.textContent = "Ask Question";
    }
}


$("askBtn").addEventListener(
    "click",
    askDocuments
);


$("questionInput").addEventListener(
    "keydown",
    (event) => {
        if (
            event.key === "Enter" &&
            (event.ctrlKey || event.metaKey)
        ) {
            event.preventDefault();
            askDocuments();
        }
    }
);