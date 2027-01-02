# My HelpDesk Lite learning log

I'm building HelpDesk Lite to learn how a real full-stack application works, from creating a ticket to securing, testing and eventually deploying the project. This is my personal record of what I tried, what I struggled with and what I learned as a student. I keep the detailed code notes, exact test results and historical checkpoints in my [technical learning history](LEARNING_LOG_TECHNICAL_HISTORY.md). The [README](README.md) and [project handover](PROJECT_HANDOVER.md) explain the current project status.

## December 17, 2026 | Understanding tickets and databases

I started by figuring out how a ticket moves through the app. I learned that a database is more than a place to save information. It also connects things together. Each ticket has its own ID, and other IDs connect it to the person who submitted it, the support team and the person assigned to it.

I used Swagger to test submitting a ticket and learned why repeating the same request shouldn't create a duplicate. I tried the app as different fictional users to make sure each person could only see what they were supposed to see. Switching from a requester to an agent helped me understand why claiming a ticket and actually starting work on it are different steps.

I also ran into database connection problems and found out that restarting an API can invalidate the old development tokens. When a port was already in use, I learned to check whether an older server was still running before trying to start another one.

## December 18, 2026 | Resolving tickets and handling deadlines

I worked on what happens after someone reports a problem. I learned why closing a ticket needs an explanation and why a requester might need to reopen it if their issue comes back. I also learned that a follow-up ticket can link back to the original without erasing what happened before.

I added priority levels and deadlines so that support agents can understand which issues need attention first. Reminders and escalations helped me see that software can do work in the background even when nobody has the app open.

One problem was that the app expected a database change that hadn't been applied yet. I learned that updating the code and updating the database are separate steps, and that an empty escalation queue doesn't always mean something is broken.

## December 20, 2026 | Following a request through the application

I wanted to better understand where information goes when I submit a form. I followed a new ticket from the web page, through Next.js and FastAPI, and into PostgreSQL. Seeing the request in the browser and testing it in Postman helped me understand how the frontend and backend communicate.

I also learned that signing in doesn't mean a user can do everything. For example, I tested an admin-only route with two different accounts and got different responses. This helped me understand why access rules need to be enforced on the server and not just by hiding a button.

I worked on public resolution history and administrator audit history. The difference is important: a requester needs to know how their issue was resolved, but they shouldn't automatically see private internal records.

## December 20-21, 2026 | Search, Excel and project documentation

I added search so people wouldn't have to scroll through a long list of tickets. I tested using words and ticket IDs, including trying to find a ticket I wasn't allowed to see. I also learned that an Excel export needs to follow the same filters and access rules as the list on the screen.

I wanted the results to update while I typed instead of having to click Search every time. I learned why a short delay before searching helps avoid sending too many requests. I also tested combining status, priority and overdue filters and clearing them again.

Around this point, I started documenting the database, API and project roadmap more carefully. Having a place to look up how everything fits together made it easier to return to the project after taking a break.

## December 21-22, 2026 | Making the ticket list easier to use

I added team, category, requester and assignee filters. When team labels weren't appearing correctly, I had to revisit the changes to the database and restart the backend. It reminded me to check the data behind a screen instead of immediately assuming the frontend is broken.

I worked on filtering by the date a ticket was last updated and sorting results. I learned why sorting just the page I'm looking at is not enough. The whole matching list needs to be sorted before it is split into pages.

I also learned how the URL can remember the current search, filters, sort and page. That means someone can refresh or return to a link without having to recreate their view. We verified these features in the local app and kept the detailed test records in the technical history.

## December 22, 2026 | Comments, private notes and attachments

I added ways for people to communicate about a ticket. Public replies are for conversations that the requester can see, while internal notes are for the support staff. I ran into problems with the internal note controls and tested the corrected workflow using different fictional staff accounts.

I also worked on uploading evidence, such as a screenshot. That taught me that accepting files is a security responsibility. The app needs to check the file and the person's permissions, and a private file should not become available just because somebody knows its address.

Local attachment testing was completed, but I still need a safer cloud storage and scanning setup before accepting real files.

## December 22-23, 2026 | Building administrator tools

I expanded the app so administrators can assign tickets, manage user accounts, organize teams and change ticket categories. I learned that a category can determine where new tickets go without changing the history of existing ones.

I also learned why some admin actions need extra protections. For example, changing permissions should be recorded, inactive accounts should not automatically regain access and the last administrator should not accidentally remove their own access. These features were tested locally with fictional accounts.

## December 23-24, 2026 | Learning Microsoft sign-in

I moved beyond the local development sign-in and worked on Microsoft Entra authentication. I learned that proving who a person is and deciding what they are allowed to do are two separate responsibilities.

I configured a development setup with a separate database and successfully tested Microsoft sign-in, creating a ticket and signing out and back in. I ran into a generic sign-in error and learned the value of getting a useful error message without revealing credentials or personal information.

I also learned why the first administrator needs to be chosen deliberately instead of automatically giving the first person who signs in admin access. I tested that setup and saw the role change in the audit history. Some additional test accounts required MFA enrollment, which I deferred instead of weakening security. Full live role and session-renewal testing is still open.

## December 24, 2026 | Archiving tickets and administrator counts

I added archiving and restoration so closed tickets could be removed from the active queue without being permanently deleted. I learned that removing something from view is not the same as deleting its history.

I also worked on the administrator counts. I learned that a dashboard needs clear definitions: an overdue ticket is still open or in progress, so overdue is not a separate status. When the counts would not load, restarting the backend fixed the issue because the running server did not yet know about the new feature.

I completed the demo checks for these features. A full historical analytics dashboard is something I want to build later.

## December 25, 2026 | Automating checks and learning Docker

I started using GitHub Actions so that the project could run checks automatically instead of depending on me remembering to run every command. The first workflow failed because of how a setting was placed. Fixing it helped me understand that the instructions for a test environment matter just as much as the tests themselves.

I learned the difference between tests, linting and dependency security checks. Tests check whether behavior works, linting looks for potential coding problems and security scanners look for known problems in libraries. None of these alone proves that an application is completely secure.

I installed Docker Desktop and learned that an image packages an application, while a container is a running copy of that image. Docker Compose helped me start a separate database and application together without using my normal development data. The local smoke test and hosted checks passed for that setup.

I also experimented with Azurite, a local way to practice using Azure file storage. I learned how temporary permissions can limit access to a single file. The storage rehearsal passed, but it was not the same as deploying production storage or scanning real files.

## December 25-27, 2026 | Browser testing and accessibility

I started using Playwright to test the app through a real browser. I learned that this is different from testing one function by itself because it checks how the actual pages, server and database work together.

I worked on responsive layouts, keyboard navigation, visible focus and making tables easier to scroll. I tested the accessibility checklist and learned that a page should work for people who cannot or do not use a mouse.

Firefox caused an unexpected problem on my Mac because the browser could not launch its temporary profile. An isolated browser data folder allowed it to start, and the full suite eventually passed. The recorded results show 38 passing scenarios each in Chromium, WebKit and Firefox. A temporary-folder cleanup warning was recorded separately from the test results.

I also learned that a reused database connection must not accidentally remember the previous user's identity. The automated checks for that issue passed. This made me appreciate how security problems can exist behind the scenes even when the interface looks fine.

## December 27, 2026 onward | Preparing for the first web release

I started preparing the app to run outside my computer. I learned why a deployed application needs different safety settings from a local demo, especially for authentication, database access and file uploads.

The staging code was designed to reject unsafe or incomplete settings rather than silently accepting them. I learned about using request IDs to investigate errors without logging private information, and about packaging images for eventual deployment.

The last recorded Phase 8 checks passed, including the API tests, frontend tests and hosted workflow. This means the staging code was tested locally and in CI, not that the app was actually running on Azure.

## January 1, 2027 | What I learned from trying Azure

I spent time trying to deploy a PostgreSQL database through Azure for Students. I thought that once I had selected the right settings, the server would just be created. Instead, I ran into several errors that were beyond the application itself.

I learned that cloud regions do not necessarily have the same resources available. West US 3 rejected the small database size I had chosen, West US 2 reported a subscription restriction and North Central US reported that it didn't have enough capacity. Even though a database size appeared in a list of available options, that didn't mean Azure could actually provide it to me.

I also learned how important it is to check the units and cost of a resource. At one point I had selected 32 TiB of storage instead of 32 GiB. The estimate jumped to thousands of dollars per month. I corrected it before deploying, and decided not to choose a much more expensive database size just to get around the availability problem.

I used Azure Cloud Shell to inspect what was left after the failed attempts. I found three virtual networks, two private DNS zones and three links. I deleted the unused staging resource group and confirmed that it no longer existed. I kept the Microsoft Entra registrations for authentication. I still need to review the subscription's billing and any other resources before considering all cloud housekeeping complete.

After spending so much time troubleshooting, I decided to pause deployment rather than rush into another platform. I still want cloud experience and to get the app online eventually, but I want to improve the project itself first.

## January 1, 2027 | Planning a more user-friendly HelpDesk Lite

I realized that although the app has a lot of working features, I am not entirely happy with how it looks or feels. Having everything on the same page makes the interface crowded, and I want the project to be something I feel proud to showcase.

I chose a modern, minimal style with a collapsible sidebar and one main accent color. I want people to click a ticket and open a separate page, with a back button that brings them to their previous list. I want the activity history to explain what happened in a way that is easy to read instead of presenting raw information.

I also want people to choose between light, dark and system appearance, adjust how compact the interface is and save their preferences. I reviewed the existing frontend and learned that it currently handles signing in, searching, opening tickets and administrator navigation together. Separating those responsibilities is the next step, and I need to make sure it doesn't break any existing permissions or actions.

For now, these are design decisions rather than completed features. My next goal is to build the shared session and navigation layer, then the new ticket pages, timeline and customization. I want to test each piece as I go and document the results honestly. Later, I would like to add analytics, notifications and further improvements to the administrator experience.

This project has taught me that making software useful is not only about writing more code. It's also about making it secure, understandable and easy for people to use.

## January 1, 2027 | Giving the app separate pages

I started making the navigation less crowded by separating the sign-in logic from the ticket list. I learned that if each page manages its own sign-in, moving to another page can make the app forget who I am. The new shared layout keeps the current session in memory while moving around the app. Refreshing the whole browser still requires signing in again, which is intentional.

The ticket list and individual tickets now have their own addresses, and I added a sidebar that can collapse. The administrator tools have their own pages, too. I kept the ticket actions and access rules that I already had instead of building them from scratch. I also started using violet as the main accent color.

One thing I wanted to preserve was the ability to go back to the same search results after viewing a ticket. The new navigation remembers the applied filter, sort and page, and is designed to return keyboard focus to the selected ticket when possible.

The automated backend tests, frontend unit tests, code checks and production build all passed. I added three browser tests for the new routes, but the environment did not allow the local test server to start. That means I still need to check the new layout and navigation in a real browser before I can say this step is fully working.

My next step is to finish those checks, then make ticket activity history easier to read and add appearance settings that are saved separately for each account.

## January 2, 2027 | Getting the browser tests running again

I got Docker Desktop to open again and tried the browser test runner. The temporary database started, the database updates and sample data loaded, and cleanup worked. However, the script stopped before opening the browser because of a compatibility issue with the older version of Bash that comes with my Mac. I learned that a script can behave differently depending on the version of the tools it runs with. We corrected the way the script passes settings to the browser and checked both the regular and Firefox settings with my Mac’s Bash version. I still need to rerun the full browser tests before I can count them as passed.

After rerunning the script, 39 of the 41 browser tests passed, including all the tests I had before the redesign. The two remaining tests found the correct access-denied messages, but also found an invisible notification that helps announce page changes to screen readers. I learned that automated tests need to be specific about which part of the page they are checking. We narrowed the checks to the main content area instead of removing the accessibility feature. I still need to run all 41 tests again to confirm the fix.

On the next run, the three new navigation tests passed, but one of the original follow-up tests timed out while opening a ticket. I learned that two things happening at almost the same time, updating search results and opening a ticket, can interfere with each other. The failure showed the ticket was still in the list instead of on its own page. We adjusted the queue so a delayed search cannot interrupt opening a ticket, and added a test that simulates a slow page load. I still need to run the expanded set of 42 tests to make sure this addresses the problem.

The next run finally passed all 42 browser tests in just over a minute. I was especially happy that the follow-up test and the new slow-navigation test both worked. The tests also confirmed that people could still only see the tickets and pages they were allowed to access, and that the old features still worked after moving everything to separate pages. I learned that fixing a bug is not the same as proving that it is fixed. Rerunning the full set of tests helped me catch another issue instead of assuming everything was fine. I still want to review the design myself, check the updated pages in other browsers and revisit the Microsoft sign-in checks. My next feature is the ticket activity timeline.

Before working on the timeline, I wanted to actually see the new layout myself. We added a preview option to the existing browser test script so I can open the real application using temporary sample tickets without touching my normal database. This lets me try each role and decide what feels crowded or confusing before changing the design further. I still need to launch the preview and review the pages.

## January 2, 2027 | Making ticket history easier to read

I opened the preview and liked the layout so far. Next, I wanted the ticket history to be easier to understand at a glance. Instead of showing lots of technical fields right away, I made ticket updates look like a timeline with the action, person and time. For an assignment change, I can now see the agent names instead of relying on their long account IDs. Priority and status changes also use labels that make sense to a person reading them. Administrators can still expand the original technical details if they need to investigate something.

I learned that changing the way information looks does not mean changing who is allowed to see it. I kept the detailed audit history available only to administrators and used a similar timeline layout for public resolution updates without exposing private notes or audit details. I also added a way to retry if the history cannot load, and kept the ability to go to older pages. The code checks passed, and I added a browser test for the timeline. I still need to run the expanded browser tests and review the new timeline in the preview.

## January 2, 2027 | Personalizing the workspace

I wanted HelpDesk Lite to feel more like an app people would enjoy using every day, so I added light mode, dark mode, and a system option that follows the computer's settings. I also added comfortable and compact spacing, a remembered sidebar setting, and a button to return to the defaults. I chose violet as the main color but kept familiar colors for warnings and ticket statuses so they still have meaning.

I learned that saving a preference on a browser is different from saving it to an actual account. We added a small database table for these choices so someone can sign back in and see their settings again, even on another device. The app does not save sign-in tokens in that table, and an administrator cannot read someone else's appearance preferences through the app. If a save fails, the app explains that the change is only for the current session.

The API tests increased from 357 to 369 and all passed. The frontend checks and production build passed too. We added two browser tests for appearance and account separation, bringing the expanded total to 45. The new database update and browser tests still need to run in the disposable environment; I want to review the whole redesign together before making final design changes.

## January 2, 2027 | Reviewing and saving the redesigned workspace

I opened the updated preview and reviewed the combined design. I am happy with how it looks for now, so I decided to save this version in Git instead of continuing to change the appearance. The redesigned ticket pages, sidebar, activity timeline and personalization settings give me a better starting point for future features.

I organized the changes into separate commits for the preference database and API, the workspace redesign and tests, and the project documentation. I also kept a copy of my earlier technical learning log so that none of my original progress is lost. This helped me see why it is useful to separate changes by purpose instead of putting everything into one commit.

The last confirmed full browser run passed 42 tests. The expanded suite now has 45 tests, but listing those tests is not the same as running them. I still need to run the whole suite with the new database update, check account isolation and test the other browsers and live Microsoft sign-in before treating this as fully verified. My visual approval is a checkpoint rather than a production release.

## January 2, 2027 | Learning from my pull request checks

I opened a pull request to bring my redesign into the development branch. I learned that GitHub automatically checks the changes before I merge them. Most checks passed, including the database setup, and 40 of the 45 browser tests passed. Four tests caught a mismatch between the words on the theme button and the name used by assistive technology. Another test had trouble simulating the audit history being unavailable. We made the button's name match its visible text and improved the way the test simulates an outage, without removing the checks.

The security check also found six issues in libraries that are included indirectly by other libraries in my project. I learned that I need to watch those dependencies too, even when I haven't changed their code myself. We updated the affected versions in the lockfile rather than turning the security check off. The local audit now reports no known vulnerabilities. I still need to confirm the updated browser tests and all the hosted checks pass before merging.


## January 2, 2027 | Closing out the redesign on GitHub

After making the corrections, I checked the pull request again. All 18 GitHub checks passed, including the updated browser tests and the security audit. This made me feel more confident that the app still worked after the redesign, and that the problems GitHub caught had been addressed.

I merged my changes into the development branch through pull request #27. I learned that this does not automatically mean the main branch has changed or that the app is live. I now have a tested starting point for the next feature, and I can start a new branch without mixing my analytics work with the redesign. I still need to check the updated app in other browsers and finish the live sign-in and manual accessibility checks before calling it a production release.

Next, I want to plan analytics and reporting so I can learn how to turn the ticket data into useful information for requesters, agents and administrators.
