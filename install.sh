#!/bin/bash

# dependencies ─────────────────────────────────────────────────────────────────

script="$(basename -- "${BASH_SOURCE[0]}")"

# keep arguments for escalation

self_arguments=("${@}")

if [ "${frobulator_loaded}" != "true" ]
then
	echo
	echo "[  >  ] Checking..."
	echo

	# use the sudo user's frobulator

	if [ -n "${SUDO_USER}" ]
	then
		USER="${SUDO_USER}"
		HOME="$(getent passwd "${SUDO_USER}" | cut -d ':' -f 6)"
	fi

	frobulator="${HOME}/.local/bin/frobulator"
	frobulator_download="$(mktemp)"

	mkdir -p "${HOME}/.local/bin"

	# fetch the latest release

	curl -s -L -o "${frobulator_download}" get.frbltr.app 2> /dev/null ||
	wget -q -O "${frobulator_download}" get.frbltr.app 2> /dev/null

	version_online="$(grep -m 1 '^update=' "${frobulator_download}")"
	version_local="$(grep -m 1 '^update=' "${frobulator}" 2> /dev/null)"

	if [[ "${version_online}" > "${version_local}" ]]
	then
		mv -f "${frobulator_download}" "${frobulator}"

		chmod +x "${frobulator}"
	fi

	rm -f "${frobulator_download}"

	if [ ! -f "${frobulator}" ]
	then
		echo "[  !  ] Unable to fetch frobulator ── [ get.frbltr.app ]"
		echo

		exit 1
	fi

	source "${frobulator}"
fi

# superuser ────────────────────────────────────────────────────────────────────

frobulator.escalate

# script ───────────────────────────────────────────────────────────────────────

frobulator.script

# version ──────────────────────────────────────────────────────────────────────

version="2026-11-28"

# usage ────────────────────────────────────────────────────────────────────────

# set option values

option_install="install"
option_uninstall="uninstall"
state_true="true"

while (( $# ))
do
	case "${1}"
	in
		-d|--dry-run)
			state_preview="${state_true}"
		;;

		-u|--uninstall)
			option="${option_uninstall}"
		;;

		-p|--purge)
			state_purge="${state_true}"
		;;

		-h|--help)
			echo
			echo -e "Usage: ./${script} -d | -u | -p | -h"
			echo
			echo -e "Options:"
			echo
			echo -e "Note:            Set ADA_INSTALL_HOME to install under another home directory."
			echo
			echo -e "-d, --dry-run    Show the installation steps as a [d]ry run."
			echo
			echo -e "-u, --uninstall  [U]ninstall ADA, keeping your settings and sessions."
			echo
			echo -e "-p, --purge      With --uninstall, also [p]urge settings, sessions,"
			echo -e "                 logs and backups."
			echo
			echo -e "-h, --help       Show [h]elp and usage information."
			echo
			echo -e "'${script}'      [ Version // ${version} ]"
			echo

			exit
		;;

		"")
			# ignore empty argument

			:
		;;

		*)
			echo
			echo -e "Usage: ./${script} -d | -u | -p | -h"
			echo
			echo -e "Unknown option: '${script} ${1}':"
			echo -e "Type './${script} -h' for help and usage information."
			echo

			exit 1

		;;

		esac

	shift

done

# purge only goes with uninstall

if [ "${state_purge}" = "${state_true}" ] && [ "${option}" != "${option_uninstall}" ]
then
	echo
	echo -e "Usage: ./${script} -d | -u | -p | -h"
	echo
	echo -e "Option '--purge' needs '--uninstall':"
	echo -e "Type './${script} -h' for help and usage information."
	echo

	exit 1
fi

# variables ────────────────────────────────────────────────────────────────────

name_executable="ada"
name_library="ada_agent"
name_python="python3"
name_git="git"
name_bubblewrap="bwrap"
name_ollama="ollama"
name_trash="gio"
command_trash="trash"
pattern_python="*.py"
extension_default=".default"
hash_system_previous="2f0c8a24153e56b379916425fe795fe81219d02eb2f93032507e222f56fc55ce"
hash_system_earlier="b7498cbdb6dede025c36e23a8ad1137ce2dc97e7bc0fd3a9ae614159a5f2653d"
stamp_backup="$(date +%Y%m%d-%H%M%S)"
version_python_major="3"
version_python_minor="10"
code_version="import sys; print(sys.version_info[0], sys.version_info[1])"
url_ollama="http://127.0.0.1:11434"
package_bubblewrap="bubblewrap"
name_service="ada-preload.service"
name_systemctl="systemctl"
name_target="default.target.wants"
name_manual="ada.1"
name_memory="memory"
name_index="MEMORY.md"

list_configuration=(
	configuration.json
	system.md
	permissions.json
	ignore
)

frobulator.locate

directory_home="${ADA_INSTALL_HOME:-${HOME}}"
directory_source="${directory_script}"
directory_source_library="${directory_source}/source/${name_library}"
directory_source_configuration="${directory_source}/resources/configuration"
directory_source_documentation="${directory_source}/resources/documentation"
directory_binary="${directory_home}/.local/bin"
directory_share="${directory_home}/.local/share/ada"
directory_library="${directory_share}/library"
directory_backup="${directory_share}/backup/${stamp_backup}"
directory_sessions="${directory_share}/sessions"
directory_logs="${directory_share}/logs"
directory_cache="${directory_share}/cache"
directory_configuration="${directory_home}/.config/ada"
directory_memory="${directory_configuration}/${name_memory}"
directory_service="${directory_home}/.config/systemd/user"
directory_target="${directory_service}/${name_target}"
directory_manual="${directory_home}/.local/share/man/man1"

file_source_executable="${directory_source}/${name_executable}"
file_executable="${directory_binary}/${name_executable}"
file_source_service="${directory_source_configuration}/${name_service}"
file_service="${directory_service}/${name_service}"
file_service_link="${directory_target}/${name_service}"
file_source_manual="${directory_source_documentation}/${name_manual}"
file_manual="${directory_manual}/${name_manual}"
file_source_index="${directory_source_configuration}/${name_memory}/${name_index}"
file_index="${directory_memory}/${name_index}"

path_library="${directory_library}/${name_library}"

# defaults ─────────────────────────────────────────────────────────────────────

if [ -z "${option}" ]
then
	option="${option_install}"
fi

# functions ────────────────────────────────────────────────────────────────────

step_run () {

	# run or preview step

	if [ "${state_preview}" = "${state_true}" ]
	then
		frobulator.inf "Would run" "[ ${*} ]"
	else
		"${@}"

		frobulator.fail "Step failed" "[ ${*} ]" || return
	fi
}

dependencies_check () {

	local path_python
	local path_git
	local path_bubblewrap
	local path_ollama
	local version_python
	local version_major
	local version_minor
	local number_found
	local number_required

	path_python="$(command -v "${name_python}")"

	path_git="$(command -v "${name_git}")"

	path_bubblewrap="$(command -v "${name_bubblewrap}")"

	path_ollama="$(command -v "${name_ollama}")"

	if [ -z "${path_python}" ]
	then
		frobulator.err "Required" "[ ${name_python} ]"

		return 1
	fi

	# major and minor python version

	version_python="$("${path_python}" -c "${code_version}")"

	read -r version_major version_minor <<< "${version_python}"

	number_found=$(( version_major * 100 + version_minor ))
	number_required=$(( version_python_major * 100 + version_python_minor ))

	if [ "${number_found}" -lt "${number_required}" ]
	then
		frobulator.err "Python ${version_python_major}.${version_python_minor} or newer required" "[ ${version_major}.${version_minor} ]"

		return 1
	fi

	if [ -z "${path_git}" ]
	then
		frobulator.err "Required" "[ ${name_git} ]"

		return 1
	fi

	if [ -z "${path_bubblewrap}" ]
	then
		frobulator.wrn "Shell and verify tools stay disabled without bubblewrap" "[ ${package_bubblewrap} ]"
	fi

	if [ -z "${path_ollama}" ]
	then
		frobulator.wrn "Ollama not found - expected at" "[ ${url_ollama} ]"
	fi
}

installation_sessions_check () {

	local path_arguments
	local path_launcher
	local index_launcher
	local pid_session
	local -a list_arguments=()
	local -a list_sessions=()

	for path_arguments in /proc/[0-9]*/cmdline
	do
		[ -O "${path_arguments}" ] || continue
		mapfile -d '' -t list_arguments 2>/dev/null < "${path_arguments}" || continue

		index_launcher=0
		if [[ ${list_arguments[0]##*/} == python* ]]
		then
			index_launcher=1
		fi
		path_launcher="${list_arguments[index_launcher]}"
		if [[ "${path_launcher}" == "${file_executable}" ]] ||
		   { [[ -n "${path_launcher}" && "${path_launcher##*/}" == "${name_executable}" ]] &&
		     { [ "${path_launcher}" -ef "${file_executable}" ] ||
		       [ "${path_arguments%/cmdline}/cwd/${path_launcher}" -ef "${file_executable}" ]; }; }
		then
			pid_session="${path_arguments%/cmdline}"
			list_sessions+=("${pid_session##*/}")
		fi
	done

	if (( ${#list_sessions[@]} ))
	then
		frobulator.err "Close the running ADA sessions before replacing the installation" "[ PIDs ${list_sessions[*]} ]"

		return 1
	fi
}

installation_backup () {

	# keep the previous installation

	if [ -e "${file_executable}" ] ||
	   [ -d "${path_library}" ]
	then
		step_run mkdir --parents "${directory_backup}" || return

		if [ -e "${file_executable}" ]
		then
			step_run cp --preserve "${file_executable}" "${directory_backup}/${name_executable}" || return
		fi

		# move old library aside

		if [ -d "${path_library}" ]
		then
			step_run mv -- "${path_library}" "${directory_backup}/${name_library}" || return
		fi

		frobulator.inf "Backed up previous installation" "[ ${directory_backup} ]"
	fi
}

library_install () {

	local file_module

	local list_modules=()

	mapfile -t list_modules < <(find "${directory_source_library}" -maxdepth 1 -type f -name "${pattern_python}")

	step_run mkdir --parents "${path_library}" "${directory_binary}" || return

	for file_module in "${list_modules[@]}"
	do
		step_run cp -- "${file_module}" "${path_library}/${file_module##*/}" || return
	done

	step_run cp -- "${file_source_executable}" "${file_executable}" || return

	step_run chmod 755 "${file_executable}" || return

	frobulator.scs "Installed" "[ ${file_executable} ]"
}

configuration_install () {

	local name_file
	local file_source
	local file_target
	local status_compare
	local hash_target

	step_run mkdir --parents "${directory_configuration}" || return

	for name_file in "${list_configuration[@]}"
	do
		file_source="${directory_source_configuration}/${name_file}"
		file_target="${directory_configuration}/${name_file}"

		if [ ! -e "${file_target}" ]
		then
			step_run cp -- "${file_source}" "${file_target}" || return

			frobulator.inf "Installed default" "[ ${file_target} ]"

			continue
		fi

		cmp --silent "${file_source}" "${file_target}"

		status_compare="${?}"

		if [ "${status_compare}" -ne 0 ] && [ "${name_file}" = "system.md" ] && [ ! -L "${file_target}" ]
		then
			hash_target="$(sha256sum -- "${file_target}")"

			if [ "${hash_target%% *}" = "${hash_system_previous}" ] || [ "${hash_target%% *}" = "${hash_system_earlier}" ]
			then
				step_run cp -- "${file_source}" "${file_target}" || return

				frobulator.inf "Updated the previous default system prompt" "[ ${file_target} ]"

				continue
			fi
		fi

		if [ "${status_compare}" -ne 0 ]
		then
			step_run cp -- "${file_source}" "${file_target}${extension_default}" || return

			frobulator.inf "Kept your ${name_file} - new default saved beside it" "[ ${name_file}${extension_default} ]"
		fi
	done
}

memory_install () {

	# add memory index once

	step_run mkdir --parents "${directory_memory}" || return

	if [ ! -e "${file_index}" ]
	then
		step_run cp -- "${file_source_index}" "${file_index}" || return

		frobulator.inf "Memory index started" "[ ${file_index} ]"
	fi
}

data_secure () {

	# secure data directories

	step_run mkdir --parents "${directory_sessions}" "${directory_logs}" "${directory_cache}" || return

	step_run chmod 700 "${directory_share}" "${directory_sessions}" "${directory_logs}" "${directory_cache}" || return
}

service_install () {

	# enable preload at login

	step_run mkdir --parents "${directory_target}" || return

	step_run cp -- "${file_source_service}" "${file_service}" || return

	if [ ! -L "${file_service_link}" ]
	then
		step_run ln --symbolic -- "../${name_service}" "${file_service_link}" || return
	fi

	frobulator.scs "Preload at login enabled" "[ ${file_service} ]"
}

service_reachable () {

	# user service manager of the real home only

	[ -z "${ADA_INSTALL_HOME}" ] && command -v "${name_systemctl}" > /dev/null && "${name_systemctl}" --user show-environment > /dev/null 2>&1
}

service_start () {

	# rebuild the model cache with the new instructions, so the first start is fast

	if ! service_reachable
	then
		frobulator.inf "Preload starts at next login" "[ ${name_service} ]"

		return 0
	fi

	step_run "${name_systemctl}" --user daemon-reload || return

	step_run "${name_systemctl}" --user start --no-block "${name_service}" || return

	frobulator.scs "Preload started" "[ ${name_service} ]"
}

service_reload () {

	# forget the removed preload service

	if ! service_reachable
	then
		return 0
	fi

	step_run "${name_systemctl}" --user daemon-reload || return
}

manual_install () {

	# install manual page

	step_run mkdir --parents "${directory_manual}" || return

	step_run cp -- "${file_source_manual}" "${file_manual}" || return

	frobulator.scs "Manual installed" "[ man ${name_executable} ]"
}

trash_check () {

	local path_trash

	# move to trash only

	path_trash="$(command -v "${name_trash}")"

	if [ -z "${path_trash}" ]
	then
		frobulator.err "Required to move files to the trash" "[ ${name_trash} ]"

		return 1
	fi
}

program_remove () {

	local path_item
	local count_removed

	local list_program=(
		"${file_service_link}"
		"${file_service}"
		"${file_executable}"
		"${file_manual}"
		"${directory_library}"
	)

	count_removed="0"

	for path_item in "${list_program[@]}"
	do
		if [ -e "${path_item}" ] || [ -L "${path_item}" ]
		then
			step_run "${name_trash}" "${command_trash}" -- "${path_item}" || return

			count_removed=$(( count_removed + 1 ))
		fi
	done

	if [ "${count_removed}" -eq 0 ]
	then
		frobulator.inf "Not installed" "[ ${file_executable} ]"

		return 0
	fi

	frobulator.scs "Uninstalled" "[ ${file_executable} ]"
}

data_remove () {

	local path_item

	local list_data=(
		"${directory_configuration}"
		"${directory_share}"
	)

	if [ "${state_purge}" != "${state_true}" ]
	then
		frobulator.inf "Kept your settings and sessions" "[ ${directory_configuration} ${directory_share} ]"

		return 0
	fi

	for path_item in "${list_data[@]}"
	do
		if [ -e "${path_item}" ]
		then
			step_run "${name_trash}" "${command_trash}" -- "${path_item}" || return
		fi
	done

	frobulator.scs "Purged settings and sessions" "[ ${directory_configuration} ${directory_share} ]"
}

# update ───────────────────────────────────────────────────────────────────────

# frobulator.update

# frobulator.upgrade

# requirements ─────────────────────────────────────────────────────────────────

list=(

)

frobulator.require ${list[@]}

list=()

# uninstallation ───────────────────────────────────────────────────────────────

if [ "${option}" = "${option_uninstall}" ]
then
	trash_check
	frobulator.complete halt

	installation_sessions_check || exit 1

	program_remove
	frobulator.complete halt

	service_reload
	frobulator.complete halt

	data_remove
	frobulator.complete halt

	frobulator.result "${script}"

	exit
fi

# installation ─────────────────────────────────────────────────────────────────

dependencies_check
frobulator.complete halt

installation_sessions_check || exit 1

installation_backup
frobulator.complete halt

library_install
frobulator.complete halt

configuration_install
frobulator.complete halt

memory_install
frobulator.complete halt

data_secure
frobulator.complete halt

service_install
frobulator.complete halt

manual_install
frobulator.complete halt

service_start
frobulator.complete halt

frobulator.result "${script}"

frobulator.scs "Done - run" "[ command ${name_executable} --workspace ${PWD} ]"
