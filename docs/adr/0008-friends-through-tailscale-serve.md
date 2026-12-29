# ADR 0008: Friends come in through Tailscale Serve, on a port of their own

Date: 2026-12-29
Status: accepted, with spec 063

It replaces the last part of point 5 of ADR 0005, which says that the app answers only this computer until backlog item 20 has an ADR.

## Context

A friend plays the other seat from their own computer (backlog item 20). Today every server listens on 127.0.0.1, and a request that arrives is taken to be the owner's. That one fact protects the menu, saved games, the owner's hand and everything about models.

What is fixed: friends connect through Tailscale, to a computer that the owner shared with them. Nothing is ever open to the internet or the local Wi-Fi. It is off by default.

So there are two questions: how a friend's request reaches the app, and how the app tells it from the owner's.

## The two ways

**A. The app listens on the Tailscale address too.** It opens a second socket on this computer's address in Tailscale, such as 100.101.102.103.

**B. The app stays on 127.0.0.1 and Tailscale Serve passes requests on.** The app opens a second port, also on 127.0.0.1. The owner runs `tailscale serve` once, and Tailscale passes what comes to `https://NAME.ts.net` to that port.

| | A. Listen on the Tailscale address | B. Tailscale Serve |
| --- | --- | --- |
| **How the app tells a friend from the owner** | By the socket that the request arrived on. The Tailscale address is for friends, 127.0.0.1 for the owner. | By the port that the request arrived on. 8797 is for friends, 8777 to 8796 for the owner. The address of the sender cannot tell: it is 127.0.0.1 for both. |
| Who opens something to other computers | The app | Tailscale. The app never does. |
| The wrong network | The app has to be sure that the address is Tailscale's. The range 100.64.0.0/10 is also used by internet providers, so a number in it is no proof. Some systems also accept a packet for one network's address on another network, so a computer on the same Wi-Fi might reach the socket. The app would have to check the sender as well. | Not possible from the app. A mistake in the owner's Tailscale settings could be: Funnel, which is Serve for the whole internet. Tailscale marks those requests, and the app refuses them. |
| Starting | Tailscale must be running first, or the address does not exist | Any order |
| Encryption | Tailscale's own. The page is plain `http`, so the browser does not send `Sec-Fetch-Site`, and one of our checks sees nothing. | Tailscale's own, and `https` in the browser. All checks work. |
| Work for the owner | Find the address, once | Turn on HTTPS for the network and run one command, once |
| What others learn | Nothing | The computer's name in Tailscale is written to a public list of certificates. It can be changed before. |
| Works for a computer shared with someone outside the network | Yes, that is what sharing is | Yes, see below |

In both, the port or socket only says that a request is not the owner's. Which seat it has comes from the secret in the link, and from nothing else.

## Decision

**B.** The app goes on listening on 127.0.0.1 only. With `--friends=https://NAME.ts.net` it opens port 8797 there for friends. Tailscale Serve passes requests to it.

1. **The port decides what can be asked.** Port 8797 has its own short list of routes. The owner's routes do not exist there, whatever the request says, also with the right link.
2. **The link decides the seat.** Tailscale also tells the app who the visitor is, in `Tailscale-User-Login`. The app does not use it: any program on this computer could write it, and a tagged device has none.
3. **Each port has one right `Host`.** 127.0.0.1 or localhost for the owner, as today. Exactly the name of the setting for friends. So a Serve that points at the owner's port by mistake gets a refusal.
4. **A request that came through Funnel is refused.** Tailscale marks it with `Tailscale-Funnel-Request`.
5. **The app does not run or change Tailscale.** The owner does, with the commands in the README.

The rule in `CLAUDE.md` stays, with one sentence more:

> **Servers bind to 127.0.0.1 only.** Friends come in through Tailscale Serve, to a port of their own that is on 127.0.0.1 too and off by default (ADR 0008).

## What was checked, and what was not

Checked on 2026-12-29. The network of the session that wrote this does not reach tailscale.com. So the docs were read as search extracts and not in full. Tailscale's source on GitHub (`main`) was read directly.

| Claim | Where from |
| --- | --- |
| Serve works for a computer shared with someone outside the network. The docs describe a friend who opens the Serve address of a shared computer. | [Serve](https://tailscale.com/docs/features/tailscale-serve), extract |
| The person who accepts a share sees that one computer, and only that person does. The shared computer cannot start connections to them. | [Sharing](https://tailscale.com/docs/features/sharing), extract |
| They must use the full name, `NAME.TAILNET.ts.net`. An invitation by email works once, and an unused one ends after 30 days. | The same page, extract |
| Serve needs HTTPS turned on for the network, and that puts the computer's name on a public list | [HTTPS](https://tailscale.com/docs/how-to/set-up-https-certificates), extract |
| With `--bg`, Serve goes on after a restart, until it is turned off | [Serve command](https://tailscale.com/docs/reference/tailscale-cli/serve), extract |
| Serve passes `Host` on unchanged, removes the visitor's own `Tailscale-User-*` and `Tailscale-Funnel-Request`, and sets the second for Funnel | [`serve.go`](https://github.com/tailscale/tailscale/blob/main/ipn/ipnlocal/serve.go): `addTailscaleIdentityHeaders` and the proxy above it |

**Not checked:**

- The friends' port of this program on a real Tailscale network. Spec 064 ends with that check, on two computers. On 2026-12-28 the owner tested Tailscale Serve with a computer shared to a second account, and a phone on mobile data opened the page. That says nothing about the friends' port.
- AC-11 to AC-13 of spec 064, the check on two computers. The owner has still to do them.
- Which ports of a shared computer a friend can reach before the owner sets a rule. The docs have a rule that limits people with a share (`autogroup:shared`) to some ports, and the README recommends one for 443 only. Whether the first policy of a new network lets them in at all was not clear from the extracts.
- How to run the `tailscale` command on a Mac, for each of the ways to install Tailscale there.
- Whether another system accepts packets for the Tailscale address from the Wi-Fi. This counts against A, and nobody tried it.

**One trap.** Tailscale can run without a network device, as `tailscaled --tun=userspace-networking`. Then it passes a connection to any port of the Tailscale address on to the same port of 127.0.0.1 (`netstack.go`, `forwardTCP`). A friend could then reach the owner's port, and a program, unlike a browser, can write any `Host`. That is so today, without this ADR. The README says not to use that mode, and to limit friends to port 443.

## Consequences

Easier:

- "Listens on 127.0.0.1 only" stays true and tested, for both ports.
- A friend's request cannot become the owner's by any header, because it arrives on another port.

Harder:

- The owner has a setup of several steps in Tailscale, and the friend needs a Tailscale account.
- Port 8797 is fixed, because Serve points at it. If it is taken, the app does not start with friends.
- Serve stays on when the app is closed. A friend then sees an error of Tailscale, and another program that takes port 8797 would be reachable for friends.

We would change our minds if Serve does not work for a shared computer in the check of spec 064, or if turning on HTTPS is too much to ask. Then A comes back, with a check of the sender's address and of the network device.
