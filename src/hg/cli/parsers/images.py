"""Base, builder, and built image commands."""

from __future__ import annotations

from hg.cli.commands import images as cmd_images
from hg.cli.parsers.common import _flag, _CHALLENGE_PATH
from hg.catalog     import base_names, builder_names
from hg.complete    import Value, directories
import argparse


def add_catalog_commands(sub: argparse._SubParsersAction) -> None:  # type: ignore[type-arg]


        ## hg bases
        bases = sub.add_parser(
            "bases",
            help    = "List, describe, search, pull, or remove base images",
            summary = "List, describe, search, pull, or remove the base images this toolkit knows.",
            example = "hg bases pull",
            section = "Images",
        )
        bases_sub = bases.add_subparsers(dest="bases_command", required=True)

        ## hg bases list
        bases_list = bases_sub.add_parser(
            "list",
            aliases = ["ls"],
            help    = "List the base images this toolkit knows",
            summary = "List the base images this toolkit knows.",
            example = "hg bases list",
        )
        bases_list.add_argument("--json", action="store_true", help="Print bases as JSON")
        bases_list.set_defaults(func=cmd_images._cmd_bases)

        ## hg bases describe
        bases_describe = bases_sub.add_parser(
            "describe",
            aliases = ["show"],
            help    = "Print a base, or every base, as JSON",
            summary = "Print one base, or every base, as JSON.",
            example = "hg bases describe web-nginx",
        )
        bases_describe.add_argument("name", nargs="?", completer=base_names(), action=Value,
                                    help="Base to describe. Defaults to every base")
        bases_describe.set_defaults(func=cmd_images._cmd_bases_describe)

        ## hg bases search
        bases_search = bases_sub.add_parser(
            "search",
            help    = "Rank bases by a query",
            summary = "Rank bases by a query against the name and the description.",
            example = "hg bases search nginx",
        )
        bases_search.add_argument("query", help="Words or a name to match")
        bases_search.set_defaults(func=cmd_images._cmd_bases_search)

        ## hg bases pull
        bases_pull = bases_sub.add_parser(
            "pull",
            help    = "Pull base images and retag them locally",
            summary = "Pull base images from Docker Hub and retag them locally.",
            example = "hg bases pull web-nginx",
        )
        bases_pull.add_argument("name", nargs="*", completer=base_names(), action=Value,
                                help="Base to pull. Repeat to pull several. Defaults to every base")
        bases_pull.set_defaults(func=cmd_images._cmd_bases_pull)

        ## hg bases remove
        bases_remove = bases_sub.add_parser(
            "remove",
            help    = "Remove base images from this machine",
            summary = "Remove base images pulled onto this machine.",
            example = "hg bases remove web-nginx",
        )
        bases_remove.add_argument("name", nargs="+", completer=base_names(), action=Value,
                                  help="Base to remove. Repeat to remove several")
        bases_remove.set_defaults(func=cmd_images._cmd_bases_remove)

        ## hg bases clean
        bases_clean = bases_sub.add_parser(
            "clean",
            help    = "Remove every base image from this machine",
            summary = "Remove every base image pulled onto this machine.",
            example = "hg bases clean",
        )
        bases_clean.set_defaults(func=cmd_images._cmd_bases_clean)

        ## hg builders
        builders = sub.add_parser(
            "builders",
            help    = "List, pull, or remove builder images",
            summary = "List, pull, or remove the builder images this toolkit knows.",
            example = "hg builders pull",
            section = "Images",
        )
        builders_sub = builders.add_subparsers(dest="builders_command", required=True)

        ## hg builders list
        builders_list = builders_sub.add_parser(
            "list",
            aliases = ["ls"],
            help    = "List the builder images this toolkit knows",
            summary = "List the builder images this toolkit knows.",
            example = "hg builders list",
        )
        builders_list.add_argument("--json", action="store_true", help="Print builders as JSON")
        builders_list.set_defaults(func=cmd_images._cmd_builders)

        ## hg builders pull
        builders_pull = builders_sub.add_parser(
            "pull",
            help    = "Pull builder images and retag them locally",
            summary = "Pull builder images from Docker Hub and retag them locally.",
            example = "hg builders pull cpp",
        )
        builders_pull.add_argument("name", nargs="*", completer=builder_names(), action=Value,
                                   help="Builder to pull. Repeat to pull several. Defaults to every builder")
        builders_pull.set_defaults(func=cmd_images._cmd_builders_pull)

        ## hg builders remove
        builders_remove = builders_sub.add_parser(
            "remove",
            help    = "Remove builder images from this machine",
            summary = "Remove builder images pulled onto this machine.",
            example = "hg builders remove cpp",
        )
        builders_remove.add_argument("name", nargs="+", completer=builder_names(), action=Value,
                                     help="Builder to remove. Repeat to remove several")
        builders_remove.set_defaults(func=cmd_images._cmd_builders_remove)

        ## hg builders clean
        builders_clean = builders_sub.add_parser(
            "clean",
            help    = "Remove every builder image from this machine",
            summary = "Remove every builder image pulled onto this machine.",
            example = "hg builders clean",
        )
        builders_clean.set_defaults(func=cmd_images._cmd_builders_clean)

        ## hg images
        images = sub.add_parser(
            "images",
            help    = "List or push challenge images",
            summary = "List or push challenge images to the author's public registry.",
            example = "hg images push --namespace xathrya",
            section = "Images",
        )
        images_sub = images.add_subparsers(dest="images_command", required=True)

        ## hg images list
        images_list = images_sub.add_parser(
            "list",
            aliases = ["ls"],
            help    = "List built challenge images",
            summary = "List each built image, its local tag, and the published reference.",
            example = "hg images list",
        )
        _flag(images_list, "--path", completer=directories, help=_CHALLENGE_PATH)
        images_list.add_argument("--json", action="store_true", help="Print images as JSON")
        images_list.set_defaults(func=cmd_images._cmd_images_list)

        ## hg images push
        images_push = images_sub.add_parser(
            "push",
            help    = "Push built challenge images to the public registry",
            summary = "Push built images and record their registry digests.",
            example = "hg images push --namespace xathrya",
        )
        _flag(images_push, "--path", completer=directories, help=_CHALLENGE_PATH)
        images_push.add_argument(
            "--namespace",
            help = "Docker Hub user or org. Defaults to HG_REGISTRY",
        )
        images_push.set_defaults(func=cmd_images._cmd_images_push)
