# Set up nightly backups with Stashbox

Losing your site is the kind of thing that only has to happen once. Stashbox backs up your WordPress database and uploads every night and keeps the last 30 copies somewhere other than your web server. This guide gets you from install to your first verified backup in about fifteen minutes.

## 1. Install the plugin

In your WordPress dashboard, go to **Plugins → Add New**, search for "Stashbox," and click **Install Now**, then **Activate**. You'll see a new **Stashbox** item in the left menu.

## 2. Open the schedule screen

Go to **Stashbox → Schedule**. This is where you decide when backups run. Most sites should leave the time at the default of 3:00 a.m., when traffic is lowest. A "retention" setting below it controls how many old backups Stashbox keeps; 30 is a sensible number for most sites.

## 3. Choose your backup profile

At the top of the schedule screen, pick the **Backup profile** you want to run nightly from the dropdown, then click **Save schedule**.

## 4. Make sure the schedule actually runs

WordPress only runs scheduled tasks when someone visits your site, so on a quiet site a 3:00 a.m. backup might not start until breakfast. To fix that, point the `DISABLE_WP_CRON` constant at your system cron and add a server cron entry that calls `wp-cron.php` every five minutes. Your host's control panel usually has a "Cron Jobs" screen for this.

## 5. Create a backup profile

Go to **Stashbox → Profiles** and click **New profile**. Give it a name like "Nightly full," tick **Database** and **Uploads**, and choose **Remote storage** as the destination.

## 6. Connect remote storage

Under **Destination**, choose **SFTP** and enter your SFTP host, username, password, and the folder path where backups should go. Click **Test connection**. A green "Connected" message means Stashbox can write to that folder.

## 7. Run your first backup

Back on **Stashbox → Profiles**, click **Run now** next to your profile. A progress bar shows each step. When it finishes, the status column says **Verified**, which means Stashbox downloaded the backup again and checked that every file matches.

## 8. Check it tomorrow

The next morning, open **Stashbox → History**. You should see last night's run with a green **Verified** badge. If it says **Missed**, go back to step 4.

That's it. Your site now backs itself up every night, and you'll get an email if a backup ever fails.
