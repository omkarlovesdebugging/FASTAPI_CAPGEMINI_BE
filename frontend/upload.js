function setUploadMessage(message, type = "") {
    const element = $("uploadMessage");

    element.textContent = message;
    element.className = `message ${type}`.trim();
}


function setDocumentMessage(message, type = "") {
    const element = $("documentMessage");

    element.textContent = message;
    element.className = `message ${type}`.trim();
}


function formatDate(value) {
    if (!value) {
        return "-";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return String(value);
    }

    return date.toLocaleString("en-IN");
}


function updateDocumentSelect(documents) {
    const select = $("documentSelect");
    const selectedDocumentId = select.value;

    select.innerHTML = `
        <option value="">
            All uploaded documents
        </option>
    `;

    documents.forEach((ragDocument) => {
        const option =
            window.document.createElement("option");

        option.value = ragDocument.document_id;
        option.textContent = ragDocument.file_name;

        select.appendChild(option);
    });

    const selectionStillExists =
        documents.some(
            (ragDocument) =>
                ragDocument.document_id ===
                selectedDocumentId
        );

    if (selectionStillExists) {
        select.value = selectedDocumentId;
    }
}


function renderDocuments(documents) {
    const tbody = $("documentRows");

    tbody.innerHTML = "";

    if (!documents.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="6">
                    No documents have been uploaded.
                </td>
            </tr>
        `;

        updateDocumentSelect([]);
        return;
    }

    documents.forEach((ragDocument) => {
        const tr =
            window.document.createElement("tr");

        tr.innerHTML = `
            <td>
                ${escapeHtml(ragDocument.file_name)}
            </td>

            <td>
                ${escapeHtml(
                    String(
                        ragDocument.file_type || ""
                    ).toUpperCase()
                )}
            </td>

            <td>
                ${Number(
                    ragDocument.character_count || 0
                ).toLocaleString("en-IN")}
            </td>

            <td>
                ${Number(
                    ragDocument.chunk_count || 0
                )}
            </td>

            <td>
                ${escapeHtml(
                    formatDate(
                        ragDocument.created_at
                    )
                )}
            </td>

            <td>
                <button
                    type="button"
                    class="danger delete-document-btn"
                >
                    Delete
                </button>
            </td>
        `;

        tr.querySelector(
            ".delete-document-btn"
        ).addEventListener(
            "click",
            () =>
                deleteRagDocument(
                    ragDocument.document_id,
                    ragDocument.file_name
                )
        );

        tbody.appendChild(tr);
    });

    updateDocumentSelect(documents);
}


async function loadDocuments() {
    try {
        const documents =
            await api("/rag/documents");

        renderDocuments(documents);
        setDocumentMessage("");
    } catch (error) {
        $("documentRows").innerHTML = `
            <tr>
                <td colspan="6">
                    Could not load documents.
                </td>
            </tr>
        `;

        setDocumentMessage(
            error.message
        );
    }
}


/*
Convert employee API data into readable document text.

The generated format is designed for RAG retrieval. Each employee
has a separate section with explicit field names.
*/
function convertEmployeesToText(employees) {
    const generationTime =
        new Date().toLocaleString("en-IN");

    const totalEmployees =
        employees.length;

    const activeEmployees =
        employees.filter(
            (employee) =>
                Boolean(employee.is_active)
        ).length;

    const totalPayroll =
        employees.reduce(
            (total, employee) =>
                total + Number(employee.salary || 0),
            0
        );

    const departments = [
        ...new Set(
            employees
                .map(
                    (employee) =>
                        employee.department
                )
                .filter(Boolean)
        ),
    ];

    const lines = [
        "EMPLOYEE DATABASE EXPORT",
        "========================",
        "",
        `Generated: ${generationTime}`,
        `Total employees: ${totalEmployees}`,
        `Active employees: ${activeEmployees}`,
        `Inactive employees: ${
            totalEmployees - activeEmployees
        }`,
        `Total payroll: INR ${totalPayroll.toFixed(2)}`,
        `Departments: ${
            departments.join(", ") || "None"
        }`,
        "",
        "EMPLOYEE RECORDS",
        "================",
        "",
    ];

    employees.forEach(
        (employee, index) => {
            lines.push(
                `Employee ${index + 1}`,
                "--------------------",
                `Employee ID: ${
                    employee.emp_id || ""
                }`,
                `Name: ${
                    employee.name || ""
                }`,
                `Role: ${
                    employee.role || ""
                }`,
                `Department: ${
                    employee.department || ""
                }`,
                `Salary: INR ${
                    Number(
                        employee.salary || 0
                    ).toFixed(2)
                }`,
                `Status: ${
                    employee.is_active
                        ? "Active"
                        : "Inactive"
                }`,
                ""
            );
        }
    );

    return lines.join("\n");
}


/*
Fetch employees from the existing API and place a generated
employee-data.txt file into the document file input.

The user can then press Upload Document.
*/
async function prepareEmployeeDataFile() {
    const prepareButton =
        $("prepareEmployeeDataBtn");

    const fileInput =
        $("documentFile");

    prepareButton.disabled = true;
    prepareButton.textContent =
        "Preparing Data...";

    setUploadMessage(
        "Fetching employee data from the database...",
        "info"
    );

    try {
        const employees = await api(
            "/employees?limit=500&offset=0"
        );

        if (
            !Array.isArray(employees) ||
            employees.length === 0
        ) {
            throw new Error(
                "No employee data was found in the database."
            );
        }

        const employeeText =
            convertEmployeesToText(employees);

        const generatedFile = new File(
            [employeeText],
            "employee-database.txt",
            {
                type: "text/plain;charset=utf-8",
                lastModified: Date.now(),
            }
        );

        /*
        DataTransfer allows JavaScript to place the generated
        file into the existing file input.
        */
        const dataTransfer =
            new DataTransfer();

        dataTransfer.items.add(
            generatedFile
        );

        fileInput.files =
            dataTransfer.files;

        setUploadMessage(
            `${employees.length} employee records prepared. ` +
            `Press "Upload Document" to send employee-database.txt.`,
            "success"
        );
    } catch (error) {
        setUploadMessage(
            error.message ||
            "Could not prepare employee data."
        );
    } finally {
        prepareButton.disabled = false;
        prepareButton.textContent =
            "Prepare Employee Data";
    }
}


async function deleteExistingEmployeeDatabaseFiles() {
    const documents = await api("/rag/documents");

    if (!Array.isArray(documents)) {
        return 0;
    }

    const existingDatabaseFiles = documents.filter(
        (ragDocument) =>
            String(ragDocument.file_name || "")
                .trim()
                .toLowerCase() === "employee-database.txt"
    );

    for (const ragDocument of existingDatabaseFiles) {
        await api(
            `/rag/documents/${
                encodeURIComponent(ragDocument.document_id)
            }`,
            {
                method: "DELETE",
            }
        );
    }

    return existingDatabaseFiles.length;
}


async function uploadDocument() {
    const fileInput = $("documentFile");
    const file = fileInput.files[0];

    if (!file) {
        setUploadMessage(
            "Select a document or prepare employee data first."
        );
        return;
    }

    const fileName = file.name.trim().toLowerCase();

    const allowedExtensions = [
        ".pdf",
        ".docx",
        ".txt",
        ".md",
    ];

    const extensionAllowed = allowedExtensions.some(
        (extension) => fileName.endsWith(extension)
    );

    if (!extensionAllowed) {
        setUploadMessage(
            "Unsupported file type. Select PDF, DOCX, TXT, or MD."
        );
        return;
    }

    /*
    This becomes true only for the file generated by
    the Prepare Employee Data button.
    */
    const isEmployeeDatabaseFile =
        fileName === "employee-database.txt";

    const uploadButton = $("uploadBtn");

    uploadButton.disabled = true;
    uploadButton.textContent = "Uploading...";

    try {
        let deletedCount = 0;

        /*
        Delete the previous database export only when the selected
        file is employee-database.txt.

        For every other file, this block is skipped completely.
        */
        if (isEmployeeDatabaseFile) {
            setUploadMessage(
                "Replacing the previous employee database document...",
                "info"
            );

            deletedCount =
                await deleteExistingEmployeeDatabaseFiles();
        }

        const formData = new FormData();
        formData.append("file", file);

        const result = await api("/rag/upload", {
            method: "POST",
            body: formData,
        });

        if (isEmployeeDatabaseFile && deletedCount > 0) {
            setUploadMessage(
                `Previous employee database replaced successfully. ` +
                `${result.chunk_count} new chunks were created.`,
                "success"
            );
        } else {
            setUploadMessage(
                `${result.file_name} uploaded successfully. ` +
                `${result.chunk_count} chunks were created.`,
                "success"
            );
        }

        fileInput.value = "";

        await loadDocuments();
    } catch (error) {
        setUploadMessage(
            error.message ||
            "The document could not be uploaded."
        );
    } finally {
        uploadButton.disabled = false;
        uploadButton.textContent = "Upload Document";
    }
}


async function deleteRagDocument(
    documentId,
    fileName
) {
    const confirmed = confirm(
        `Delete the document "${fileName}"?`
    );

    if (!confirmed) {
        return;
    }

    try {
        await api(
            `/rag/documents/${
                encodeURIComponent(documentId)
            }`,
            {
                method: "DELETE",
            }
        );

        setDocumentMessage(
            `${fileName} was deleted.`,
            "success"
        );

        await loadDocuments();
    } catch (error) {
        setDocumentMessage(
            error.message
        );
    }
}


$("prepareEmployeeDataBtn").addEventListener(
    "click",
    prepareEmployeeDataFile
);


$("uploadBtn").addEventListener(
    "click",
    uploadDocument
);


$("refreshDocumentsBtn").addEventListener(
    "click",
    loadDocuments
);


loadDocuments();