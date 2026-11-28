"""Main menu: choose a role. Doctor and Nurse also enter their staff ID (D3)."""
from __future__ import annotations

from ..model import HPMSError, StaffRole
from ..services import Services
from .administrator_menu import AdministratorMenu
from .console import Console, InputCancelled
from .doctor_menu import DoctorMenu
from .nurse_menu import NurseMenu
from .receptionist_menu import ReceptionistMenu


class MainMenu:
    def __init__(self, services: Services, console: Console) -> None:
        self.services = services
        self.console = console

    def run(self) -> None:
        c = self.console
        while True:
            c.heading("Hospital Patient Management System")
            c.say("[1] Receptionist  [2] Doctor  [3] Nurse  [4] Administrator  [0] Exit")
            try:
                choice = c.ask("Choose a role")
            except InputCancelled:
                continue
            if choice == "0":
                c.say("Goodbye.")
                return
            try:
                self.select_role(choice)
            except InputCancelled:
                c.say("  Cancelled.")
            except HPMSError as exc:
                c.error(str(exc))

    def select_role(self, choice: str) -> None:
        s, c = self.services, self.console
        if choice == "1":
            ReceptionistMenu(s, c).show()
        elif choice == "2":
            staff = s.staff.identify(c.ask_id("Doctor staff ID (e.g. D001)"), StaffRole.DOCTOR)
            DoctorMenu(s, c, staff.id).show()
        elif choice == "3":
            staff = s.staff.identify(c.ask_id("Nurse staff ID (e.g. N001)"), StaffRole.NURSE)
            NurseMenu(s, c, staff.id).show()
        elif choice == "4":
            AdministratorMenu(s, c).show()
        else:
            c.error("Please choose 0-4.")
