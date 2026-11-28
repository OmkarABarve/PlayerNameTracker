from huggingface_hub import HfApi

api = HfApi()

repo_id = "SoccerNet/SoccerNet_raw_HQ"

games = api.list_repo_tree(
    repo_id=repo_id,
    repo_type="dataset",
    revision="videos-720p",
    path_in_repo="england_epl/2015-2016",
    recursive=False,
)

for item in games:
    path = item.path
    if "Liverpool" in path and "Manchester City" in path:
        print(path)
