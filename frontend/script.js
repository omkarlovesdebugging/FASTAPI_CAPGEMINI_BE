const API_BASE_URL =
    "https://fastapi-capgemini-backend.onrender.com";

// const API_BASE_URL =
//     "http://127.0.0.1:8000";

let editingEmployeeId = null;

const $ = (id) => document.getElementById(id);

const money = (value) =>
    new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2,
    }).format(Number(value || 0));


async function api(path, options = {}) {
    const headers = {
        ...(options.headers || {}),
    };

    /*
    Do not set Content-Type for FormData.
    The browser must add the multipart boundary automatically.
    */
    if (!(options.body instanceof FormData)) {
        headers["Content-Type"] = "application/json";
    }

    const response = await fetch(
        `${API_BASE_URL}${path}`,
        {
            ...options,
            headers,
        }
    );

    if (!response.ok) {
        let detail = `Request failed (${response.status})`;

        try {
            const errorData = await response.json();

            if (typeof errorData.detail === "string") {
                detail = errorData.detail;
            } else if (errorData.detail) {
                detail = JSON.stringify(errorData.detail);
            }
        } catch (_) {
            // Keep the original error message.
        }

        throw new Error(detail);
    }

    return response.status === 204
        ? null
        : response.json();
}


function setApiStatus(online) {
    const element = $("apiStatus");

    element.textContent = online
        ? "API connected"
        : "API not connected";

    element.className =
        `status ${online ? "online" : "offline"}`;
}


async function loadSummary() {
    const data = await api("/analytics/summary");

    $("totalEmployees").textContent =
        data.total_employees || 0;

    $("activeEmployees").textContent =
        data.active_employees || 0;

    $("totalPayroll").textContent =
        money(data.total_payroll);

    $("averageSalary").textContent =
        money(data.average_salary);
}


function renderEmployees(employees) {
    const tbody = $("employeeRows");

    tbody.innerHTML = "";

    if (!employees.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="7">No employees found.</td>
            </tr>
        `;

        return;
    }

    employees.forEach((emp) => {
        const tr = document.createElement("tr");

        tr.innerHTML = `
            <td>${escapeHtml(emp.emp_id)}</td>

            <td>${escapeHtml(emp.name)}</td>

            <td>${escapeHtml(emp.role)}</td>

            <td>${escapeHtml(emp.department)}</td>

            <td>${money(emp.salary)}</td>

            <td>
                <span class="badge ${
                    emp.is_active ? "active" : "inactive"
                }">
                    ${emp.is_active ? "Active" : "Inactive"}
                </span>
            </td>

            <td class="actions">
                <button
                    type="button"
                    class="secondary edit-btn"
                >
                    Edit
                </button>

                <button
                    type="button"
                    class="secondary status-btn"
                >
                    ${emp.is_active ? "Deactivate" : "Activate"}
                </button>

                <button
                    type="button"
                    class="danger delete-btn"
                >
                    Delete
                </button>
            </td>
        `;

        tr.querySelector(".edit-btn").addEventListener(
            "click",
            () => startEdit(emp)
        );

        tr.querySelector(".status-btn").addEventListener(
            "click",
            () =>
                changeStatus(
                    emp.emp_id,
                    !Boolean(emp.is_active)
                )
        );

        tr.querySelector(".delete-btn").addEventListener(
            "click",
            () => deleteEmployee(emp.emp_id)
        );

        tbody.appendChild(tr);
    });
}


function escapeHtml(value) {
    const div = document.createElement("div");

    div.textContent = String(value ?? "");

    return div.innerHTML;
}


async function loadEmployees(
    path = "/employees?limit=500&offset=0"
) {
    try {
        const employees = await api(path);

        renderEmployees(employees);

        $("tableMessage").textContent = "";

        setApiStatus(true);
    } catch (error) {
        setApiStatus(false);

        $("tableMessage").textContent = error.message;
    }
}


function startEdit(emp) {
    editingEmployeeId = emp.emp_id;

    $("formTitle").textContent =
        `Edit ${emp.emp_id}`;

    $("cancelEditBtn").classList.remove("hidden");

    $("empId").value = emp.emp_id;
    $("empId").disabled = true;

    $("name").value = emp.name;
    $("role").value = emp.role;
    $("department").value = emp.department;
    $("salary").value = emp.salary;

    $("isActive").checked =
        Boolean(emp.is_active);

    window.scrollTo({
        top: 0,
        behavior: "smooth",
    });
}


function resetForm() {
    editingEmployeeId = null;

    $("employeeForm").reset();

    $("isActive").checked = true;
    $("empId").disabled = false;

    $("formTitle").textContent =
        "Add employee";

    $("cancelEditBtn").classList.add("hidden");
}


$("employeeForm").addEventListener(
    "submit",
    async (event) => {
        event.preventDefault();

        const body = {
            emp_id: $("empId").value.trim(),
            name: $("name").value.trim(),
            role: $("role").value.trim(),
            department:
                $("department").value.trim(),
            salary: Number($("salary").value),
            is_active: $("isActive").checked,
        };

        try {
            if (editingEmployeeId) {
                const {
                    emp_id,
                    ...updates
                } = body;

                await api(
                    `/employees/${
                        encodeURIComponent(editingEmployeeId)
                    }`,
                    {
                        method: "PUT",
                        body: JSON.stringify(updates),
                    }
                );
            } else {
                await api("/employees", {
                    method: "POST",
                    body: JSON.stringify(body),
                });
            }

            $("formMessage").textContent =
                editingEmployeeId
                    ? "Employee updated."
                    : "Employee created.";

            $("formMessage").className =
                "message success";

            resetForm();

            await refreshAll();
        } catch (error) {
            $("formMessage").textContent =
                error.message;

            $("formMessage").className =
                "message";
        }
    }
);


$("cancelEditBtn").addEventListener(
    "click",
    resetForm
);


$("searchBtn").addEventListener(
    "click",
    () => {
        const name =
            $("searchInput").value.trim();

        const department =
            $("departmentFilter").value.trim();

        if (name) {
            loadEmployees(
                `/employees/search/by-name?q=${
                    encodeURIComponent(name)
                }`
            );
        } else if (department) {
            loadEmployees(
                `/employees/department/${
                    encodeURIComponent(department)
                }`
            );
        } else {
            loadEmployees();
        }
    }
);


$("resetBtn").addEventListener(
    "click",
    () => {
        $("searchInput").value = "";
        $("departmentFilter").value = "";

        loadEmployees();
    }
);


async function changeStatus(
    empId,
    isActive
) {
    try {
        await api(
            `/employees/${
                encodeURIComponent(empId)
            }/status?is_active=${isActive}`,
            {
                method: "PATCH",
            }
        );

        await refreshAll();
    } catch (error) {
        $("tableMessage").textContent =
            error.message;
    }
}


async function deleteEmployee(empId) {
    const confirmed = confirm(
        `Delete employee ${empId}?`
    );

    if (!confirmed) {
        return;
    }

    try {
        await api(
            `/employees/${
                encodeURIComponent(empId)
            }`,
            {
                method: "DELETE",
            }
        );

        await refreshAll();
    } catch (error) {
        $("tableMessage").textContent =
            error.message;
    }
}


async function refreshAll() {
    await Promise.all([
        loadEmployees(),

        loadSummary().catch((error) => {
            console.error(
                "Summary error:",
                error
            );
        }),
    ]);
}


refreshAll();