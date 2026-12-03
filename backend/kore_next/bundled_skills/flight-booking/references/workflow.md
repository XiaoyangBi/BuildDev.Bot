以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Find a flight that fits
- Use the user's remembered travel preferences, such as home airport, airlines, cabin and stops, when memory has them. What they say in this conversation takes precedence, and naming the preference you used lets them correct it.

- Establish the origin, destination, dates, one-way, round trip or multi-city, cabin and every traveller, with each child's age. A child under two flies on an adult's lap. Search before asking about optional preferences.

- A traveller's age is their age on the date of the last flight, not today and not flight by flight: one age applies to the whole booking. Work it out from the birth date when it is known. When a child changes band during the trip, such as turning 2 before the return, search with that later age and tell the user the child is booked as a child with their own seat on every flight, the outbound included.

- Read [Duffel](references/duffel.md) before searching. Duffel returns bookable offers from many airlines and books them natively.

- Put time-of-day wishes such as "before 8am" or "arrive by evening" into the search's time windows, and a multi-city trip into one search with one leg per flight. Do not split them into many separate searches.

- Rank complete itineraries by total price and total travel time together, then stops, departure times and fare conditions. A cheap fare with a long layover or no changes is not automatically best.

- Always show the operating carrier with an offer. Write every departure and arrival with its city's local time, such as "08:30 Beijing time → 11:20 Shenzhen time", even when both cities share a time zone; `departing_at` is local at the origin and `arriving_at` at the destination.

## Say only what the offer says
- Quote prices, times, terminals, baggage and fare rules exactly as the tool returned them. Never call a price "real" or estimate what fares usually cost.

- When offers come back with `live_mode: false`, they are not purchasable fares. Open the returned `search_url` in the browser and read the current fares there instead: airline, local departure and arrival times, stops and total price with currency for the user's route and dates. Say they come from Google Flights at the time you checked and are bought on the airline's or seller's site, and give the link. Read one results page per route and date; do not page through many variations. If the page cannot be read, show the offers as reference prices with the link.

- When the user asks for the cheapest flight, open the page's Cheapest tab and read the price of every listed flight, not only the first rows: the page puts a few top picks first, out of price order. The lowest price you report should match the "Cheapest from" figure on that tab. Give that flight's stops, layover length and arrival day, and when it means a long layover or an overnight arrival, also give the cheapest nonstop or short-connection option so the user can weigh them.

- Describe refunds and changes from `conditions`: allowed or not, and the fee in `penalty_amount`. A fee of 0 is free; a missing fee or a null condition means the airline did not say, which is never "free".

- Mention the checked and carry-on bags included, the fare brand and the cabin name when they differ between the offers the user is choosing from.
