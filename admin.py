import phonenumbers
import typer
from rich.console import Console
from rich.table import Table

import db  # Your translated db.py

app = typer.Typer(help="CLI to manage the Greeter Proxy database")
console = Console()


@app.command()
def add(
    phone: str = typer.Option(
        ..., "--phone", "-p", help="Phone number (e.g., +1555...)"
    ),
    role: str = typer.Option(..., "--role", "-r", help="Role (greeter or evaluator)"),
    name: str = typer.Option(..., "--name", "-n", help="Name of the person"),
):
    """Add a new user (Greeter or Evaluator)"""
    try:
        if role not in ["greeter", "evaluator"]:
            raise ValueError('Role must be either "greeter" or "evaluator"')

        # Parse and validate phone number
        try:
            parsed_number = phonenumbers.parse(phone, "US")
            if not phonenumbers.is_valid_number(parsed_number):
                raise ValueError("Invalid phone number format")
            clean_phone = phonenumbers.format_number(
                parsed_number, phonenumbers.PhoneNumberFormat.E164
            )
        except Exception:
            raise ValueError(f"Invalid phone number format: {phone}")

        db.add_user(clean_phone, role, name)
        console.print(
            f"[green]Successfully added {role}: {name} ({clean_phone})[/green]"
        )

    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")


@app.command()
def list():
    """List all users in the database"""
    # Direct query for the list view to handle ordering
    cursor = db.conn.cursor()
    cursor.execute("SELECT * FROM users ORDER BY role, name")
    users = cursor.fetchall()

    if not users:
        console.print("No users found")
        return

    table = Table(title="Users")
    table.add_column("ID", justify="right")
    table.add_column("Phone Number")
    table.add_column("Role")
    table.add_column("Name")

    for user in users:
        table.add_row(str(user["id"]), user["phone_number"], user["role"], user["name"])

    console.print(table)


@app.command()
def remove(identifier: str):
    """Remove a user by name or phone number"""
    cursor = db.conn.cursor()
    cursor.execute(
        """
        SELECT * FROM users
        WHERE phone_number = ?
        OR LOWER(name) = LOWER(?)
    """,
        (identifier, identifier),
    )
    matches = cursor.fetchall()

    if not matches:
        console.print(f'[yellow]User not found: "{identifier}"[/yellow]')
        return

    if len(matches) > 1:
        console.print(
            f'[bold red]Ambiguous request.[/bold red] Multiple users found for "{identifier}":'
        )
        # Reuse list logic or show subset
        for m in matches:
            console.print(f"- {m['name']} ({m['phone_number']})")
        console.print("Please run the command again using the specific Phone Number.")
        return

    user_to_delete = matches[0]
    cursor.execute("DELETE FROM users WHERE id = ?", (user_to_delete["id"],))
    db.conn.commit()

    console.print(
        f"[green]Removed {user_to_delete['role']}: {user_to_delete['name']} ({user_to_delete['phone_number']})[/green]"
    )


@app.command()
def status():
    """Show the current active evaluator conversation"""
    active_phone = db.get_last_active_evaluator()

    if not active_phone:
        console.print(
            "System Status: [bold blue]Idle[/bold blue] (No active conversation)"
        )
        return

    user = db.get_user_by_phone(active_phone)
    display_name = user.name if user else "Unknown User"

    console.print("System Status: [bold green]Active Conversation[/bold green]")
    console.print(
        f"    Routing Greeter replies to: [bold]{display_name}[/bold] ({active_phone})"
    )


@app.command()
def reset():
    """Force clear the active conversation"""
    cursor = db.conn.cursor()
    cursor.execute("DELETE FROM system_state WHERE key = 'last_active_evaluator'")
    db.conn.commit()
    console.print(
        "Conversation state reset. System is now [bold blue]Idle[/bold blue]."
    )


if __name__ == "__main__":
    app()
