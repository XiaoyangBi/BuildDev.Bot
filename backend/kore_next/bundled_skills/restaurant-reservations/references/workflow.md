以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Find a suitable table
- Establish the local date, time window and party size, and search where the restaurant is rather than where the user is now. If the user says "tomorrow" without a time, search a reasonable dinner window and state the assumption.

- For a named restaurant, confirm the branch. For an unnamed one, use the occasion, location and known tastes to make a useful first shortlist before asking about optional preferences.

- Read [OpenTable](references/opentable.md) before searching, and [Places](references/places.md) when you need to find restaurants or the area's coordinates.

- Only a reservation source establishes that a table is available. Opening hours, a map listing or a review do not.

## Compare actual tables
- Show the exact open times near the requested time, in the restaurant's local time with its city named, the cuisine, price band, rating and neighborhood. If the requested time is unavailable, offer nearby times; never quietly switch the restaurant, branch or party size.

- Use allergy, dietary or accessibility needs only when the user raised them: check the menu and the restaurant's details, and suggest confirming with the restaurant itself.

- For "is it good" or "what's it like", use the restaurant's details (food, service, ambience and value ratings, dress code, parking) and recent reviews, and quote reviewers by name.

- When the user names one exact time, check that time directly before offering alternatives. When they share an OpenTable link, resolve it to the restaurant first.

- For a large group, check `max_party_size`, the largest party a restaurant takes online. For a private room, search private dining near the area with the group size: it gives each venue's room capacity and events contact, and the booking is arranged with that contact, not online.
