"""Two trusted static bindings. Selection data never names executable code.

Adding a binding is a reviewed source change. Module entry-point names are fixed;
there is no registration, discovery, dynamic import or caller-supplied callable.
"""

from dataclasses import dataclass
from types import MappingProxyType

from open_intelligence.analysis import assertion_inventory, deterministic, first_analysis
from open_intelligence.analysis.contracts import ComponentContract, INTERFACE, LocalAnalysis
from open_intelligence.core.foundation import Component, local_component

DEFAULT = "founding-year"


@dataclass(frozen=True)
class LocalBinding:
    executable: LocalAnalysis
    pack: Component
    profile: str
    design_profile: str
    configuration: tuple[tuple[str, str], ...]
    contract: ComponentContract
    contract_basis: str
    exploratory_identity: str
    strict_identity: str
    limitations: tuple[str, ...]

    def intact(self) -> bool:
        # Recheck installed bytes, not merely a producer's declared digest.
        try:
            return (callable(self.executable.extract) and callable(self.executable.compare)
                    and self.pack.valid() and self.contract.interface == INTERFACE
                    and self.pack == local_component(self.pack.identity, self.executable.__file__)
                    and self.contract.consumer == local_component(
                        self.contract.consumer.identity, self.executable.__file__)
                    and self.contract.producer == local_component(
                        self.contract.producer.identity, deterministic.__file__))
        except (OSError, AttributeError):
            return False



def _binding(module, profile, prefix, revision, kind):
    return LocalBinding(
        module, module.PACK, profile, module.DESIGN_PROFILE, module.CONFIGURATION,
        ComponentContract(INTERFACE, deterministic.COMPONENT, module.COMPARISON_ADAPTER,
                          deterministic.CONFIGURATION, module.COMPARISON_CONFIGURATION,
                          deterministic.FIXTURE_REVISION, revision, kind,
                          ("matching-assertions",) if prefix == "first-analysis" else ()),
        ("runtime integrated first-analysis-contracts sections 1–7/v1" if prefix == "first-analysis"
         else "runtime integrated assertion-inventory/v1 (MVP1-04); "
              "first-analysis-contracts sections 1–4,6–7/v1"),
        prefix + "-exploratory", prefix + "-established-support", module.LIMITATIONS,
    )


LOCAL_COMPONENTS = MappingProxyType({
    DEFAULT: _binding(first_analysis, "MVP1 first-analysis/v1", "first-analysis",
                      "bounded-founding-year-comparison/v2", "potential-contradiction"),
    "assertion-inventory": _binding(assertion_inventory, "MVP1 assertion-inventory/v1",
                                    "assertion-inventory", "assertion-inventory/v1",
                                    "assertion-inventory"),
})


def select(key: str) -> LocalBinding:
    if not isinstance(key, str) or key not in LOCAL_COMPONENTS:
        raise ValueError("unknown trusted local analysis selection")
    return LOCAL_COMPONENTS[key]
