"""English and Traditional Chinese (Taiwan) report strings."""

from __future__ import annotations

STRINGS = {
    "en": {
        "weekly_report": "TubeScout weekly review",
        "channel_summary": "Channel summary",
        "subscribers": "Subscribers",
        "handle": "Handle",
        "shorts": "Shorts",
        "long_form": "Long-form",
        "videos": "Videos",
        "median_views": "Median views",
        "median_likes": "Median likes",
        "median_comments": "Median comments",
        "median_duration": "Median duration (seconds)",
        "cadence": "Cadence (videos / week)",
        "delta": "Delta since last snapshot",
        "no_previous": "No previous snapshot is stored yet. Run `tubescout snapshot` to start tracking growth.",
        "previous_snapshot": "Previous snapshot",
        "subscriber_delta": "Subscriber delta",
        "top_outliers": "Top outliers",
        "outlier_score": "Outlier",
        "views": "Views",
        "likes": "Likes",
        "comments": "Comments",
        "duration": "Duration",
        "uploaded": "Uploaded",
        "url": "URL",
        "title": "Title",
        "type": "Type",
        "views_delta": "Views Δ",
        "likes_delta": "Likes Δ",
        "comments_delta": "Comments Δ",
        "limitations": (
            "Public metadata only. TubeScout cannot see YouTube Studio metrics such as CTR, "
            "impressions, retention curves, or viewed-vs-swiped."
        ),
        "compare_title": "Channel comparison",
        "search_title": "Search results",
        "channel_title": "Channel analytics",
        "snapshot_title": "Snapshot saved",
        "new_video": "first observed",
        "hashtag_title": "Hashtag feed",
        "hashtag": "Hashtag",
        "count": "Count",
        "shorts_count": "Shorts",
        "long_form_count": "Long-form",
        "co_hashtags": "Top co-occurring hashtags",
        "hashtag_sample": (
            "Hashtag feeds are YouTube's public, partial, ranking-ordered sample. "
            "They are not a complete catalog and not private analytics."
        ),
        "hashtag_empty": "The public hashtag feed returned no videos.",
        "hashtag_unavailable": "The public hashtag feed was unavailable.",
        "channel": "Channel",
        "short_flag": "Short",
        "playlist_title": "Playlist analytics",
        "playlist": "Playlist",
        "owner": "Owner",
        "item_count": "Public item count",
        "sampled_count": "Sampled videos",
        "position": "Position",
        "total_runtime": "Total runtime",
        "sequence_insight": "Sequence insight",
        "best_positions": "Highest-view positions in this sample",
        "first_half_median": "First-half median views",
        "second_half_median": "Second-half median views",
        "trend": "View trend along playlist order",
        "trend_declining": "Later sampled positions have lower median views than earlier ones.",
        "trend_rising": "Later sampled positions have higher median views than earlier ones.",
        "trend_flat": "Median views stay similar across the sampled playlist order.",
        "trend_insufficient": "Not enough public view counts to estimate a playlist-order trend.",
        "playlist_sample": (
            "Playlist analytics use public metadata only. Private or unlisted playlists, "
            "hidden view counts, and YouTube Studio metrics are unavailable. "
            "Sequence notes are public-data estimates, not retention or traffic-source data."
        ),
        "playlist_empty": "The public playlist returned no videos.",
        "playlist_unavailable": "The public playlist was unavailable.",
        "live_title": "Live stream analytics",
        "streams_url": "Streams tab",
        "timezone": "Timezone",
        "upcoming": "Upcoming",
        "live_now": "Live now",
        "past_live": "Past live",
        "unknown_status": "Unknown",
        "status": "Status",
        "scheduled": "Scheduled",
        "published": "Published",
        "past_live_median": "Past-stream median views",
        "regular_upload_median": "Regular-upload median views",
        "past_vs_regular": "Past streams vs regular uploads",
        "best_weekday": "Best weekday for past streams",
        "best_hour": "Best hour for past streams",
        "live_sample": (
            "Live and premiere analytics use public /streams metadata only. "
            "Concurrent viewer counts, live chat, Super Chat, and YouTube Studio metrics "
            "are not available through this path."
        ),
        "live_empty": "The public streams tab returned no live streams or premieres.",
        "live_unavailable": "The public streams tab was unavailable.",
        "weekday_1": "Monday",
        "weekday_2": "Tuesday",
        "weekday_3": "Wednesday",
        "weekday_4": "Thursday",
        "weekday_5": "Friday",
        "weekday_6": "Saturday",
        "weekday_7": "Sunday",
        "insufficient_schedule": "Not enough dated past streams to rank a weekday or hour.",
    },
    "zh-TW": {
        "weekly_report": "TubeScout 每週頻道回顧",
        "channel_summary": "頻道摘要",
        "subscribers": "訂閱人數",
        "handle": "帳號",
        "shorts": "Shorts 短影音",
        "long_form": "長影片",
        "videos": "影片",
        "median_views": "觀看次數中位數",
        "median_likes": "按讚數中位數",
        "median_comments": "留言數中位數",
        "median_duration": "片長中位數（秒）",
        "cadence": "更新頻率（每週影片數）",
        "delta": "與上次快照的成長",
        "no_previous": "尚無先前快照。請先執行 `tubescout snapshot` 以便追蹤成長。",
        "previous_snapshot": "上次快照時間",
        "subscriber_delta": "訂閱人數變化",
        "top_outliers": "表現突出的影片",
        "outlier_score": "爆發分數",
        "views": "觀看次數",
        "likes": "按讚數",
        "comments": "留言數",
        "duration": "片長",
        "uploaded": "上傳日期",
        "url": "網址",
        "title": "標題",
        "type": "類型",
        "views_delta": "觀看成長",
        "likes_delta": "按讚成長",
        "comments_delta": "留言成長",
        "limitations": (
            "僅使用公開中繼資料。TubeScout 無法取得 YouTube 工作室的點閱率、曝光次數、"
            "續看率曲線，或 Shorts 的觀看／滑過比例。"
        ),
        "compare_title": "頻道比較",
        "search_title": "搜尋結果",
        "channel_title": "頻道分析",
        "snapshot_title": "已儲存快照",
        "new_video": "本次才觀測到",
        "hashtag_title": "Hashtag 主題標籤動態",
        "hashtag": "主題標籤",
        "count": "筆數",
        "shorts_count": "Shorts 短影音",
        "long_form_count": "長影片",
        "co_hashtags": "常見共現主題標籤",
        "hashtag_sample": (
            "Hashtag 動態是 YouTube 公開、不完整、依排序抽出的樣本，"
            "不是完整目錄，也不是私人分析數據。"
        ),
        "hashtag_empty": "這個公開 Hashtag 動態沒有影片。",
        "hashtag_unavailable": "目前無法取得這個公開 Hashtag 動態。",
        "channel": "頻道",
        "short_flag": "Short",
        "playlist_title": "播放清單分析",
        "playlist": "播放清單",
        "owner": "擁有者",
        "item_count": "公開項目數",
        "sampled_count": "抽樣影片數",
        "position": "順位",
        "total_runtime": "總片長",
        "sequence_insight": "順序觀察",
        "best_positions": "這次樣本中觀看次數較高的順位",
        "first_half_median": "前半段觀看次數中位數",
        "second_half_median": "後半段觀看次數中位數",
        "trend": "依播放清單順序的觀看趨勢",
        "trend_declining": "抽樣後半段的觀看次數中位數低於前半段。",
        "trend_rising": "抽樣後半段的觀看次數中位數高於前半段。",
        "trend_flat": "抽樣範圍內，前後段的觀看次數中位數大致相近。",
        "trend_insufficient": "公開觀看次數不足，無法推估播放清單順序趨勢。",
        "playlist_sample": (
            "播放清單分析只使用公開中繼資料。私人或未公開清單、隱藏觀看次數，"
            "以及 YouTube 工作室數據都無法取得。"
            "順序觀察是公開資料推估，不是續看率或流量來源。"
        ),
        "playlist_empty": "這個公開播放清單沒有影片。",
        "playlist_unavailable": "目前無法取得這個公開播放清單。",
        "live_title": "直播與首播分析",
        "streams_url": "直播分頁",
        "timezone": "時區",
        "upcoming": "即將開始",
        "live_now": "直播中",
        "past_live": "已結束直播",
        "unknown_status": "狀態不明",
        "status": "狀態",
        "scheduled": "預定時間",
        "published": "公開時間",
        "past_live_median": "已結束直播觀看次數中位數",
        "regular_upload_median": "一般上傳觀看次數中位數",
        "past_vs_regular": "已結束直播相對一般上傳",
        "best_weekday": "已結束直播表現較佳的星期",
        "best_hour": "已結束直播表現較佳的時段",
        "live_sample": (
            "直播與首播分析只使用公開 /streams 分頁中繼資料。"
            "同時在線人數、聊天室、超級留言與 YouTube 工作室數據都無法透過這條路徑取得。"
        ),
        "live_empty": "這個公開直播分頁沒有直播或首播。",
        "live_unavailable": "目前無法取得這個公開直播分頁。",
        "weekday_1": "星期一",
        "weekday_2": "星期二",
        "weekday_3": "星期三",
        "weekday_4": "星期四",
        "weekday_5": "星期五",
        "weekday_6": "星期六",
        "weekday_7": "星期日",
        "insufficient_schedule": "有日期的已結束直播不足，無法排出較佳星期或時段。",
    },
}


def translate(lang: str, key: str) -> str:
    table = STRINGS.get(lang) or STRINGS["en"]
    return table.get(key) or STRINGS["en"][key]


def normalize_lang(lang: str | None) -> str:
    if not lang:
        return "en"
    cleaned = lang.strip()
    if cleaned.lower() in {"zh-tw", "zh_tw", "zh-hant", "zh-hant-tw"}:
        return "zh-TW"
    if cleaned.lower() in {"en", "en-us", "en-gb"}:
        return "en"
    raise ValueError("lang must be 'en' or 'zh-TW'.")
