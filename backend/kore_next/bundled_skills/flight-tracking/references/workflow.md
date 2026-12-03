以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Answer a status question
- Identify the flight number, the local departure date and the airports from the request, the conversation or memory. "Today" means today at the departure airport; when today's and tomorrow's flights both fit, say which one you picked. Codeshares, repeated flight numbers and local dates make a flight number alone ambiguous. Use Flight Booking when the user is choosing a new flight.

- Read the dated flight from FlightAware, even for "when's my flight?" or a remembered time, since memory identifies the trip but does not verify its schedule. Pick the source by date: live status from 10 days ago to 2 days ahead, the airline schedule for later dates up to a year ahead, and history for older flights. A schedule is the airline's plan, not live status; say so and offer to check again closer to departure.

- For a flight booked with Flight Booking, look it up by the operating carrier's flight number (`operating_flight`) and the local departure date, since a codeshare number may not be tracked.

- Label scheduled, estimated and actual times as such. Gate times (`*_out`, `*_in`) and runway times (`*_off`, `*_on`) are different events: departure from the gate is not takeoff, and landing is not arrival at the gate. For a pickup, give the gate arrival time.

- Show each departure in the origin airport's local time and each arrival in the destination airport's local time, using the `*_local` fields, and name the city with every time, such as "lands 20:55 San Francisco time". Add the user's own local time only as a labelled extra.

- Give a reason for a delay only from the data: a late inbound aircraft (look up `inbound_fa_flight_id`), an airport delay reason, or weather at either airport. Otherwise say no reason was given. An airport without a delay does not explain or rule out a single flight's delay.

- For "where is it now", read the flight's position: altitude, speed and the latest timestamp, with the estimated arrival from its status.

- A missing signal or a delayed feed establishes neither a cancellation nor a safe connection. `cancelled: true` only means FlightAware stopped tracking the flight. Confirm a consequential change, such as a cancellation or a gate change before a tight connection, on the operating airline's status page.

- A one-time status check does not create monitoring. For ongoing updates on a booked trip, use the scheduled-tasks Skill with a status check that stands on its own.

## Check an airport
- For "is SFO delayed?" read the airport's delay level and reasons, and say that individual flights can still be late. For a departures or arrivals board, filter by airline and time window rather than paging through every flight.

- For "I'll miss it, what's next?", list the next flights between the two airports, then search them with Flight Booking: a flight on the board is only an option until Flight Booking shows a fare for it. When it cannot be booked here, give the Google Flights link and the airline's own site. A ticket bought elsewhere is changed through its airline or seller.
