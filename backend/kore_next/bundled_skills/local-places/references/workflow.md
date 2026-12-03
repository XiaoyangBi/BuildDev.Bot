以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Find places that fit
- Search where the user is going, not where they are now, unless they ask for something nearby. Put the area in the query when there is no coordinate.

- Use known tastes, budget and the occasion to make a useful first shortlist before asking about optional preferences.

- Read [Places](references/places.md) before searching.

## Compare and present
- Show the name, area, rating with its review count, price level and whether it is open at the time the user cares about. A high rating with few reviews is weaker evidence than a slightly lower rating with many.

- Opening hours change. For a visit at a specific time, check the place's actual hours for that day, which include holiday exceptions for the coming week, and say they can change.

- Hours are the place's local time; name the city with them, such as "open until 20:00 San Francisco time", when the user may be elsewhere or the time matters.

- Credit Google Maps, link each place to its Google Maps page, and name each review author you quote.

- Use Restaurant Reservations when the user wants a table, since a listing does not show availability.

- In an incoming A2A session, send booking and availability requests to the main conversation through `peer-connections`.
