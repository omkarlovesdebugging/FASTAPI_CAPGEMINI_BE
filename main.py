import os
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import List, Optional

import pymysql
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymysql.cursors import DictCursor


# ---------------------------------------------------------
# Environment configuration
# ---------------------------------------------------------

load_dotenv()


def get_db():
    """
    Create and return a new TiDB Cloud connection.

    Each API request opens a connection and closes it after
    completing the database operation.
    """
    required_variables = [
        "TIDB_HOST",
        "TIDB_USER",
        "TIDB_PASSWORD",
        "TIDB_DATABASE",
    ]

    missing_variables = [
        variable
        for variable in required_variables
        if not os.getenv(variable)
    ]

    if missing_variables:
        raise RuntimeError(
            "Missing environment variables: "
            + ", ".join(missing_variables)
        )

    return pymysql.connect(
        host=os.getenv("TIDB_HOST"),
        port=int(os.getenv("TIDB_PORT", "4000")),
        user=os.getenv("TIDB_USER"),
        password=os.getenv("TIDB_PASSWORD"),
        database=os.getenv("TIDB_DATABASE"),
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
        ssl={
            "check_hostname": True,
        },
        connect_timeout=10,
        read_timeout=30,
        write_timeout=30,
    )


# ---------------------------------------------------------
# Database initialization
# ---------------------------------------------------------

def initialize_database():
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS employees (
                    emp_id VARCHAR(100) PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    role VARCHAR(255) NOT NULL,
                    department VARCHAR(255) NOT NULL,
                    salary DECIMAL(12, 2) NOT NULL
                        CHECK (salary >= 0),
                    is_active TINYINT NOT NULL DEFAULT 1
                        CHECK (is_active IN (0, 1))
                )
                """
            )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="Enterprise Employee Management API",
    lifespan=lifespan,
)


# Enable CORS so the frontend can communicate with FastAPI.
# For production, replace "*" with the actual frontend URL.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://fastapi-capgemini-be.onrender.com/"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------
# Helper functions
# ---------------------------------------------------------

def normalize_employee(employee: Optional[dict]):
    """
    Convert TiDB values into JSON-friendly values.
    DECIMAL columns may be returned as Python Decimal objects.
    """
    if employee is None:
        return None

    result = dict(employee)

    if isinstance(result.get("salary"), Decimal):
        result["salary"] = float(result["salary"])

    if "is_active" in result:
        result["is_active"] = bool(result["is_active"])

    return result


def normalize_employees(employees: list):
    return [normalize_employee(employee) for employee in employees]


# ---------------------------------------------------------
# Pydantic request models
# ---------------------------------------------------------

class EmployeeCreate(BaseModel):
    emp_id: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=255)
    role: str = Field(..., min_length=1, max_length=255)
    department: str = Field(..., min_length=1, max_length=255)
    salary: float = Field(..., ge=0)
    is_active: bool = True


class EmployeeUpdate(BaseModel):
    name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=255,
    )
    role: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=255,
    )
    department: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=255,
    )
    salary: Optional[float] = Field(default=None, ge=0)
    is_active: Optional[bool] = None


class SalaryAdjustment(BaseModel):
    percentage: float


# ---------------------------------------------------------
# System endpoints
# ---------------------------------------------------------

@app.get("/", tags=["System"])
def home():
    return {
        "message": "Enterprise Employee Management API is running"
    }


@app.get("/database-status", tags=["System"])
def database_status():
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    DATABASE() AS database_name,
                    VERSION() AS database_version
                """
            )

            result = cursor.fetchone()

        return {
            "status": "connected",
            **result,
        }

    except pymysql.MySQLError as error:
        raise HTTPException(
            status_code=503,
            detail=f"Database connection failed: {error}",
        ) from error

    finally:
        connection.close()


# ---------------------------------------------------------
# Create and list
# ---------------------------------------------------------

# 1. Create a single employee
@app.post("/employees", status_code=201, tags=["CRUD"])
def create_employee(employee: EmployeeCreate):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO employees (
                    emp_id,
                    name,
                    role,
                    department,
                    salary,
                    is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    employee.emp_id.strip(),
                    employee.name.strip(),
                    employee.role.strip(),
                    employee.department.strip(),
                    employee.salary,
                    int(employee.is_active),
                ),
            )

        connection.commit()

        return {
            "message": "Employee created",
            "employee": {
                "emp_id": employee.emp_id.strip(),
                "name": employee.name.strip(),
                "role": employee.role.strip(),
                "department": employee.department.strip(),
                "salary": employee.salary,
                "is_active": employee.is_active,
            },
        }

    except pymysql.err.IntegrityError as error:
        connection.rollback()

        if error.args and error.args[0] == 1062:
            raise HTTPException(
                status_code=409,
                detail="Employee ID already exists",
            ) from error

        raise HTTPException(
            status_code=400,
            detail="Invalid employee data",
        ) from error

    except pymysql.MySQLError as error:
        connection.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Database error: {error}",
        ) from error

    finally:
        connection.close()


# 2. Get all employees
@app.get("/employees", tags=["CRUD"])
def get_all_employees(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM employees
                ORDER BY emp_id
                LIMIT %s OFFSET %s
                """,
                (limit, offset),
            )

            rows = cursor.fetchall()

        return normalize_employees(rows)

    finally:
        connection.close()


# ---------------------------------------------------------
# Search and filter
#
# Keep these routes before GET /employees/{emp_id}.
# ---------------------------------------------------------

# 3. Search employees by partial name
@app.get("/employees/search/by-name", tags=["Search & Filter"])
def search_by_name(q: str = Query(..., min_length=1)):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM employees
                WHERE LOWER(name) LIKE LOWER(%s)
                ORDER BY name
                """,
                (f"%{q.strip()}%",),
            )

            rows = cursor.fetchall()

        return normalize_employees(rows)

    finally:
        connection.close()


# 4. Filter employees within a salary range
@app.get(
    "/employees/filter/salary-range",
    tags=["Search & Filter"],
)
def filter_by_salary(
    min_salary: float = Query(default=0, ge=0),
    max_salary: float = Query(default=1_000_000, ge=0),
):
    if min_salary > max_salary:
        raise HTTPException(
            status_code=400,
            detail="min_salary cannot be greater than max_salary",
        )

    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM employees
                WHERE salary BETWEEN %s AND %s
                ORDER BY salary DESC
                """,
                (min_salary, max_salary),
            )

            rows = cursor.fetchall()

        return normalize_employees(rows)

    finally:
        connection.close()


# 5. Filter employees by department
@app.get(
    "/employees/department/{dept_name}",
    tags=["Search & Filter"],
)
def get_by_department(dept_name: str):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM employees
                WHERE LOWER(department) = LOWER(%s)
                ORDER BY name
                """,
                (dept_name.strip(),),
            )

            rows = cursor.fetchall()

        return normalize_employees(rows)

    finally:
        connection.close()


# 6. Filter employees by role
@app.get(
    "/employees/role/{role_name}",
    tags=["Search & Filter"],
)
def get_by_role(role_name: str):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM employees
                WHERE LOWER(role) = LOWER(%s)
                ORDER BY name
                """,
                (role_name.strip(),),
            )

            rows = cursor.fetchall()

        return normalize_employees(rows)

    finally:
        connection.close()


# ---------------------------------------------------------
# Bulk and status operations
#
# Keep /employees/bulk before /employees/{emp_id}.
# ---------------------------------------------------------

# 7. Bulk create multiple employees
@app.post(
    "/employees/bulk",
    status_code=201,
    tags=["Bulk & Status"],
)
def bulk_create_employees(employees: List[EmployeeCreate]):
    if not employees:
        raise HTTPException(
            status_code=400,
            detail="Employee list cannot be empty",
        )

    records = [
        (
            employee.emp_id.strip(),
            employee.name.strip(),
            employee.role.strip(),
            employee.department.strip(),
            employee.salary,
            int(employee.is_active),
        )
        for employee in employees
    ]

    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO employees (
                    emp_id,
                    name,
                    role,
                    department,
                    salary,
                    is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                records,
            )

        connection.commit()

        return {
            "message": (
                f"{len(records)} employees added successfully"
            )
        }

    except pymysql.err.IntegrityError as error:
        connection.rollback()

        if error.args and error.args[0] == 1062:
            raise HTTPException(
                status_code=409,
                detail="One or more Employee IDs already exist",
            ) from error

        raise HTTPException(
            status_code=400,
            detail="One or more employee records are invalid",
        ) from error

    except pymysql.MySQLError as error:
        connection.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Database error: {error}",
        ) from error

    finally:
        connection.close()


# 8. Give a percentage raise or cut
@app.patch(
    "/employees/{emp_id}/adjust-salary",
    tags=["Bulk & Status"],
)
def adjust_salary(
    emp_id: str,
    payload: SalaryAdjustment,
):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT salary
                FROM employees
                WHERE emp_id = %s
                """,
                (emp_id,),
            )

            row = cursor.fetchone()

            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail="Employee not found",
                )

            previous_salary = float(row["salary"])

            new_salary = round(
                previous_salary
                * (1 + payload.percentage / 100),
                2,
            )

            if new_salary < 0:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Salary adjustment cannot result "
                        "in a negative salary"
                    ),
                )

            cursor.execute(
                """
                UPDATE employees
                SET salary = %s
                WHERE emp_id = %s
                """,
                (new_salary, emp_id),
            )

        connection.commit()

        return {
            "emp_id": emp_id,
            "previous_salary": previous_salary,
            "percentage": payload.percentage,
            "new_salary": new_salary,
        }

    except HTTPException:
        connection.rollback()
        raise

    except pymysql.MySQLError as error:
        connection.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Database error: {error}",
        ) from error

    finally:
        connection.close()


# 9. Activate or deactivate an employee
@app.patch(
    "/employees/{emp_id}/status",
    tags=["Bulk & Status"],
)
def toggle_employee_status(
    emp_id: str,
    is_active: bool = Query(...),
):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE employees
                SET is_active = %s
                WHERE emp_id = %s
                """,
                (int(is_active), emp_id),
            )

            updated_count = cursor.rowcount

        if updated_count == 0:
            connection.rollback()

            raise HTTPException(
                status_code=404,
                detail="Employee not found",
            )

        connection.commit()

        state = "activated" if is_active else "deactivated"

        return {
            "message": f"Employee '{emp_id}' {state}",
            "emp_id": emp_id,
            "is_active": is_active,
        }

    except HTTPException:
        raise

    except pymysql.MySQLError as error:
        connection.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Database error: {error}",
        ) from error

    finally:
        connection.close()


# ---------------------------------------------------------
# Single employee operations
# ---------------------------------------------------------

# 10. Get one employee by ID
@app.get("/employees/{emp_id}", tags=["CRUD"])
def get_employee(emp_id: str):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM employees
                WHERE emp_id = %s
                """,
                (emp_id,),
            )

            row = cursor.fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Employee not found",
            )

        return normalize_employee(row)

    finally:
        connection.close()


# 11. Update employee details
@app.put("/employees/{emp_id}", tags=["CRUD"])
def update_employee(
    emp_id: str,
    updates: EmployeeUpdate,
):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM employees
                WHERE emp_id = %s
                """,
                (emp_id,),
            )

            existing = cursor.fetchone()

            if existing is None:
                raise HTTPException(
                    status_code=404,
                    detail="Employee not found",
                )

            data = {
                "name": (
                    updates.name.strip()
                    if updates.name is not None
                    else existing["name"]
                ),
                "role": (
                    updates.role.strip()
                    if updates.role is not None
                    else existing["role"]
                ),
                "department": (
                    updates.department.strip()
                    if updates.department is not None
                    else existing["department"]
                ),
                "salary": (
                    updates.salary
                    if updates.salary is not None
                    else existing["salary"]
                ),
                "is_active": (
                    int(updates.is_active)
                    if updates.is_active is not None
                    else existing["is_active"]
                ),
                "emp_id": emp_id,
            }

            cursor.execute(
                """
                UPDATE employees
                SET
                    name = %(name)s,
                    role = %(role)s,
                    department = %(department)s,
                    salary = %(salary)s,
                    is_active = %(is_active)s
                WHERE emp_id = %(emp_id)s
                """,
                data,
            )

        connection.commit()

        salary = data["salary"]

        if isinstance(salary, Decimal):
            salary = float(salary)

        return {
            "message": "Employee updated",
            "employee": {
                "emp_id": emp_id,
                "name": data["name"],
                "role": data["role"],
                "department": data["department"],
                "salary": salary,
                "is_active": bool(data["is_active"]),
            },
        }

    except HTTPException:
        connection.rollback()
        raise

    except pymysql.MySQLError as error:
        connection.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Database error: {error}",
        ) from error

    finally:
        connection.close()


# 12. Delete an employee
@app.delete("/employees/{emp_id}", tags=["CRUD"])
def delete_employee(emp_id: str):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                DELETE FROM employees
                WHERE emp_id = %s
                """,
                (emp_id,),
            )

            deleted_count = cursor.rowcount

        if deleted_count == 0:
            connection.rollback()

            raise HTTPException(
                status_code=404,
                detail="Employee not found",
            )

        connection.commit()

        return {
            "message": f"Employee '{emp_id}' deleted",
            "emp_id": emp_id,
        }

    except HTTPException:
        raise

    except pymysql.MySQLError as error:
        connection.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Database error: {error}",
        ) from error

    finally:
        connection.close()


# ---------------------------------------------------------
# Analytics
# ---------------------------------------------------------

# 13. Company payroll and headcount summary
@app.get("/analytics/summary", tags=["Analytics"])
def company_summary():
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    COUNT(*) AS total_employees,
                    SUM(
                        CASE
                            WHEN is_active = 1 THEN 1
                            ELSE 0
                        END
                    ) AS active_employees,
                    ROUND(
                        COALESCE(SUM(salary), 0),
                        2
                    ) AS total_payroll,
                    ROUND(
                        COALESCE(AVG(salary), 0),
                        2
                    ) AS average_salary
                FROM employees
                """
            )

            stats = cursor.fetchone()

        if isinstance(stats.get("total_payroll"), Decimal):
            stats["total_payroll"] = float(
                stats["total_payroll"]
            )

        if isinstance(stats.get("average_salary"), Decimal):
            stats["average_salary"] = float(
                stats["average_salary"]
            )

        return stats

    finally:
        connection.close()


# 14. Department breakdown
@app.get("/analytics/departments", tags=["Analytics"])
def department_breakdown():
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    department,
                    COUNT(*) AS headcount,
                    ROUND(
                        COALESCE(SUM(salary), 0),
                        2
                    ) AS department_payroll,
                    ROUND(
                        COALESCE(AVG(salary), 0),
                        2
                    ) AS avg_salary
                FROM employees
                GROUP BY department
                ORDER BY department
                """
            )

            rows = cursor.fetchall()

        for row in rows:
            if isinstance(
                row.get("department_payroll"),
                Decimal,
            ):
                row["department_payroll"] = float(
                    row["department_payroll"]
                )

            if isinstance(row.get("avg_salary"), Decimal):
                row["avg_salary"] = float(
                    row["avg_salary"]
                )

        return rows

    finally:
        connection.close()


# 15. Top N highest-paid employees
@app.get("/analytics/top-earners", tags=["Analytics"])
def top_earners(
    top_n: int = Query(default=5, ge=1, le=100),
):
    connection = get_db()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM employees
                ORDER BY salary DESC
                LIMIT %s
                """,
                (top_n,),
            )

            rows = cursor.fetchall()

        return normalize_employees(rows)

    finally:
        connection.close()