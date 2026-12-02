"""Sign your site's logged-in members in to embedded Predoza games."""

from predoza._version import SDK, __version__
from predoza.embed import EmbedSnippet
from predoza.handoff import EndpointResult, HandoffEndpoint, HandoffInput
from predoza.host_sign_in import HostSignIn
from predoza.member import Member, MemberDirectory
from predoza.sealer import TicketSealer
from predoza.site_key import InvalidSiteKey, SiteKey

__all__ = [
    "SDK",
    "EmbedSnippet",
    "EndpointResult",
    "HandoffEndpoint",
    "HandoffInput",
    "HostSignIn",
    "InvalidSiteKey",
    "Member",
    "MemberDirectory",
    "SiteKey",
    "TicketSealer",
    "__version__",
]
