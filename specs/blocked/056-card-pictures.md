# Spec 056 is blocked: the pages of Scryfall cannot be read

## The sentence

Section 4: "The network of the session that wrote this does not reach scryfall.com or
company.wizards.com, so nobody read the pages in full, and **nothing was tried against Scryfall**.
The builder reads the pages below first. If one of them contradicts this spec, rule 8 of
`AGENT_PROTOCOL.md` applies."

## What happened

On 2026-12-28 the builder asked for each page once, with its web fetch tool. All seven pages on
scryfall.com answered `403 Forbidden`:

- https://scryfall.com/docs/api
- https://scryfall.com/docs/api/rate-limits
- https://scryfall.com/docs/api/images
- https://scryfall.com/docs/api/cards/collection
- https://scryfall.com/docs/api/layouts
- https://scryfall.com/blog/new-webp-images-jpeg-deprecations-237
- https://scryfall.com/blog/user-agent-and-accept-header-now-required-on-the-api-225

The seven requests went out at the same time. None was sent again, no other way to the pages was
tried, and nothing was asked of `api.scryfall.com` or `*.scryfall.io`. No contradiction was found,
because nothing was read. Why Scryfall refuses the tool is not known, and it says nothing either
way about what the app would get.

The Fan Content Policy of Wizards loaded, but the tool gives only short quotes, so it was not read
in full either. The quotes agree with the spec on free access, no logos and the first words of the
note ("is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by").
The end of the note was not quoted. The page says "Last Updated: November 15, 2017". It also says
that logos and trademarks already in Wizards' material may be used "as long as they aren't changed
in any way", which the spec keeps by showing the whole card.

## Ways to read it

1. The pages must be read before any code. The owner reads them in their own browser, or saves
   them to a folder outside the repository for the builder, who then compares each rule of the
   table. This is what the builder suggests.
2. The owner accepts the table as it is, from search extracts, and the builder writes the code
   without the reading. AC-17 is then the first real try.

Reading the pages with a headless browser would get around a refusal by Scryfall, so the builder
did not do it.

## What is needed to go on

The owner's choice between the two. For the first, the text of the seven pages or the owner's word
that the table in section 4 matches them, and the same for the Wizards page.

## What has changed

Nothing but this note. No code, no test, and no request by the app.
