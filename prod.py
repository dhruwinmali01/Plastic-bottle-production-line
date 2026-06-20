"""
prod.py
==========================
A teaching example: simulate a plastic bottle production line in Python.

Concepts demonstrated:
- Dataclasses for plain data (components, bottles)
- Enums for fixed sets of states
- Abstract base classes (ABCs) for a common station interface
- Composition: a ProductionLine is built from Stations
- Queues to pass work between stations
- Simple statistics / quality control with randomness
"""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from enum import Enum, auto
from turtle import pen
from typing import Deque, List, Optional


# ---------------------------------------------------------------------------
# 1. Domain model: what *is* a plastic bottle?
# ---------------------------------------------------------------------------

class Quality(Enum):
    """Quality grade assigned by inspection stations."""
    OK = auto()
    DEFECTIVE = auto()


@dataclass
class Component:
    """A generic part that goes into a bottle (body, label, safety ring, cap)."""
    name: str
    serial: int
    quality: Quality = Quality.OK


@dataclass
class PlasticBottle:
    """Finished or in-progress bottle: a composition of components."""
    serial: int
    Plastic_Body: Optional[Component] = None
    Label: Optional[Component] = None
    Safety_Ring: Optional[Component] = None
    cap: Optional[Component] = None
    quality: Quality = Quality.OK
    packaged: bool = False

    def is_complete(self) -> bool:
        """Has every component been installed?"""
        return all([self.Plastic_Body, self.Label, self.Safety_Ring, self.cap])


# ---------------------------------------------------------------------------
# 2. Stations: each step on the line is its own class
# ---------------------------------------------------------------------------

class Station(ABC):
    """Abstract base for any station on the line.

    Every concrete station must implement `process`, which takes one item
    from its input and returns the (possibly transformed) item, or None
    if the item should be discarded (e.g., failed QC).
    """

    def __init__(self, name: str, defect_rate: float = 0.0):
        self.name = name
        self.defect_rate = defect_rate
        self.processed = 0
        self.rejected = 0

    @abstractmethod
    def process(self, item):
        ...

    def _maybe_defect(self) -> Quality:
        """Helper: simulate manufacturing variance."""
        return (
            Quality.DEFECTIVE
            if random.random() < self.defect_rate
            else Quality.OK
        )

    def log(self, message: str) -> None:
        print(f"[{self.name:<18}] {message}")


class ComponentMaker(Station):
    """Manufactures one type of component (Plastic Body, Label, ...)."""

    def __init__(self, component_name: str, defect_rate: float = 0.05):
        super().__init__(name=f"Make {component_name}", defect_rate=defect_rate)
        self.component_name = component_name
        self._counter = 0

    def process(self, _ignored=None) -> Component:
        self._counter += 1
        self.processed += 1
        part = Component(
            name=self.component_name,
            serial=self._counter,
            quality=self._maybe_defect(),
        )
        self.log(f"produced {part.name}#{part.serial} -> {part.quality.name}")
        return part


class QualityControl(Station):
    """Discards defective components before they reach assembly."""

    def process(self, item: Component) -> Optional[Component]:
        self.processed += 1
        if item.quality is Quality.DEFECTIVE:
            self.rejected += 1
            self.log(f"REJECT {item.name}#{item.serial}")
            return None
        self.log(f"pass   {item.name}#{item.serial}")
        return item


class AssemblyStation(Station):
    """Combines four good components into a single plastic bottle."""

    def __init__(self, defect_rate: float = 0.02):
        super().__init__(name="Assembly", defect_rate=defect_rate)
        self._counter = 0

    def process(self, parts: dict) -> PlasticBottle:
        self._counter += 1
        self.processed += 1
        bottle = PlasticBottle(
            serial=self._counter,
            Plastic_Body=parts["Plastic_Body"],
            Label=parts["Label"],
            Safety_Ring=parts["Safety_Ring"],
            cap=parts["cap"],
            quality=self._maybe_defect(),  # assembly itself can fail
        )
        self.log(f"assembled PlasticBottle#{bottle.serial} -> {bottle.quality.name}")
        return bottle


class FinalInspection(Station):
    """Final QC: a plastic bottle must be complete *and* non-defective."""

    def process(self, bottle: PlasticBottle) -> Optional[PlasticBottle]:
        self.processed += 1
        if not bottle.is_complete() or bottle.quality is Quality.DEFECTIVE:
            self.rejected += 1
            self.log(f"REJECT PlasticBottle#{bottle.serial}")
            return None
        self.log(f"pass   PlasticBottle#{bottle.serial}")
        return bottle


class Packaging(Station):
    """Wraps the plastic bottle — the last step before shipping."""

    def __init__(self):
        super().__init__(name="Packaging")

    def process(self, bottle: PlasticBottle) -> PlasticBottle:
        self.processed += 1
        bottle.packaged = True
        self.log(f"packaged PlasticBottle#{bottle.serial}")
        return bottle


# ---------------------------------------------------------------------------
# 3. The production line: orchestrates the stations
# ---------------------------------------------------------------------------

class ProductionLine:
    """Runs the whole line for a target number of plastic bottles."""

    COMPONENT_NAMES = ("Plastic_Body", "Label", "Safety_Ring", "cap")

    def __init__(self):
        # One maker + one QC per component
        self.makers = {n: ComponentMaker(n) for n in self.COMPONENT_NAMES}
        self.qcs = {n: QualityControl(name=f"QC {n}") for n in self.COMPONENT_NAMES}
        # Queues hold *good* components waiting for assembly
        self.bins: dict[str, Deque[Component]] = {
            n: deque() for n in self.COMPONENT_NAMES
        }
        self.assembly = AssemblyStation()
        self.final_qc = FinalInspection(name="Final QC")
        self.packaging = Packaging()
        self.shipped: List[PlasticBottle] = []

    # -- internal helpers ----------------------------------------------------

    def _refill_bins(self) -> None:
        """Make + inspect components until each bin has at least one."""
        for name in self.COMPONENT_NAMES:
            while not self.bins[name]:
                raw = self.makers[name].process()
                inspected = self.qcs[name].process(raw)
                if inspected is not None:
                    self.bins[name].append(inspected)

    def _assemble_one(self) -> Optional[PlasticBottle]:
        parts = {n: self.bins[n].popleft() for n in self.COMPONENT_NAMES}
        bottle = self.assembly.process(parts)
        bottle = self.final_qc.process(bottle)
        if bottle is None:
            return None
        return self.packaging.process(bottle)

    # -- public API ----------------------------------------------------------

    def run(self, target: int) -> None:
        """Produce `target` shippable plastic bottles."""
        print(f"\n=== Starting production: target = {target} plastic bottles ===\n")
        while len(self.shipped) < target:
            self._refill_bins()
            bottle = self._assemble_one()
            if bottle is not None:
                self.shipped.append(bottle)
        self._report()

    def _report(self) -> None:
        print("\n=== Production report ===")
        all_stations: list[Station] = [
            *self.makers.values(),
            *self.qcs.values(),
            self.assembly,
            self.final_qc,
            self.packaging,
        ]
        for s in all_stations:
            print(
                f"{s.name:<18} processed={s.processed:<4} rejected={s.rejected}"
            )
        print(f"\nShipped plastic bottles: {len(self.shipped)}")


# ---------------------------------------------------------------------------
# 4. Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    random.seed(42)  # reproducible classroom output
    ProductionLine().run(target=5)
    