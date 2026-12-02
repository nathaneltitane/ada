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

version="2026-12-02"

# usage ────────────────────────────────────────────────────────────────────────

# set before the help text

frobulator.locate

file_source_settings="${directory_script}/source/ada_agent/configuration.py"
pattern_model='^[[:space:]]*"model":[[:space:]]*"([^"]+)"'
option_install="install"
option_uninstall="uninstall"
state_true="true"

list_lines_settings=()

# default model from the source

mapfile -t list_lines_settings < "${file_source_settings}"

for line_settings in "${list_lines_settings[@]}"
do
	if [[ "${line_settings}" =~ ${pattern_model} ]]
	then
		name_model="${BASH_REMATCH[1]}"

		break
	fi

done

list_lines_settings=()

while (( $# ))
do
	case "${1}"
	in
		-d|--dry-run)
			state_preview="${state_true}"
		;;

		-o|--ollama)
			state_ollama="${state_true}"
		;;

		-m|--model)
			state_model="${state_true}"
		;;

		-u|--uninstall)
			option="${option_uninstall}"
		;;

		-p|--purge)
			state_purge="${state_true}"
		;;

		-h|--help)
			echo
			echo -e "Usage: ./${script} -d | -o | -m | -u | -p | -h"
			echo
			echo -e "Options:"
			echo
			echo -e "Note:            Set ADA_INSTALL_HOME to install under another home directory."
			echo
			echo -e "-d, --dry-run    Show the installation steps as a [d]ry run."
			echo
			echo -e "-o, --ollama     Install [o]llama with its official installer when missing."
			echo
			echo -e "-m, --model      Download the default [m]odel when missing."
			echo
			echo -e "                 [ ${name_model} ]"
			echo
			echo -e "-u, --uninstall  Run [u]ninstallation of ADA, keeping your settings and sessions."
			echo
			echo -e "-p, --purge      With --uninstall, also [p]urge settings, sessions,"
			echo -e "                 logs and backups."
			echo
			echo -e "-h, --help       Show [h]elp and usage information."
			echo
			echo -e "'${script}'     [ Version // ${version} ]"
			echo

			exit
		;;

		"")
			# handle empty argument:
			# use default values specified in script

			:
		;;

		*)
			echo
			echo -e "Usage: ./${script} -d | -o | -m | -u | -p | -h"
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
	echo -e "Usage: ./${script} -d | -o | -m | -u | -p | -h"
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
name_curl="curl"
name_ollama="ollama"
name_trash="gio"
name_shell="bash"
name_root="root"
command_trash="trash"
command_pull="pull"
pattern_python="*.py"
extension_default=".default"
stamp_backup="$(date +%Y%m%d-%H%M%S)"
version_python_major="3"
version_python_minor="10"
code_version="import sys; print(sys.version_info[0], sys.version_info[1])"
url_ollama="http://127.0.0.1:11434"
url_installer_ollama="https://ollama.com/install.sh"
path_version="/api/version"
path_tags="/api/tags"
seconds_request="5"
seconds_ollama_wait="120"
seconds_ollama_retry="5"
name_installer_ollama="${url_installer_ollama##*/}"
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

list_requirements=(
	"${name_bubblewrap}"
	"${name_curl}"
	"${name_git}"
	"${name_python}"
)

list_requirements_uninstall=(
	"${name_trash}"
)

directory_home="${ADA_INSTALL_HOME:-${HOME}}"
directory_source="${directory_script}"
directory_source_library="${directory_source}/source/${name_library}"
directory_source_configuration="${directory_source}/resources/configuration"
directory_source_memory="${directory_source_configuration}/${name_memory}"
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

file_executable="${directory_binary}/${name_executable}"
file_service="${directory_service}/${name_service}"
file_service_link="${directory_target}/${name_service}"
file_manual="${directory_manual}/${name_manual}"
file_index="${directory_memory}/${name_index}"

path_library="${directory_library}/${name_library}"

# defaults ─────────────────────────────────────────────────────────────────────

if [ -z "${option}" ]
then
	option="${option_install}"
fi

# functions ────────────────────────────────────────────────────────────────────

step_run () {

	# use to run or preview a step

	if [ "${state_preview}" = "${state_true}" ]
	then
		frobulator.inf "Would run" "[ ${*} ]"
	else
		"${@}"

		frobulator.fail "Step failed" "[ ${*} ]" || return
	fi

}

requirements_install () {

	# use to install missing requirements

	local name_command
	local path_command
	local user_current

	local -a list_missing=()

	# missing commands only

	for name_command in "${@}"
	do
		path_command="$(command -v "${name_command}")"

		if [ -z "${path_command}" ]
		then
			list_missing+=("${name_command}")
		fi

	done

	if [ "${#list_missing[@]}" -eq 0 ]
	then
		return 0
	fi

	if [ "${state_preview}" = "${state_true}" ]
	then
		frobulator.inf "Would install" "[ ${list_missing[*]} ]"

		return 0
	fi

	# install as root

	list=("${list_missing[@]}")

	frobulator.assess "${list[@]}"

	frobulator.fail "Requirements not installed" "[ ${list_missing[*]} ]" || return

	user_current="$(id -u -n)"

	# root run ends here

	if [ "${user_current}" = "${name_root}" ]
	then
		frobulator.result "${script}"

		exit
	fi

	# check again as the user

	for name_command in "${list_missing[@]}"
	do
		path_command="$(command -v "${name_command}")"

		if [ -z "${path_command}" ]
		then
			frobulator.err "Required" "[ ${name_command} ]"

			return 1
		fi

	done

}

python_check () {

	# use to check the python version

	local path_python
	local version_python
	local version_major
	local version_minor
	local number_found
	local number_required

	path_python="$(command -v "${name_python}")"

	# preview without python

	if [ "${state_preview}" = "${state_true}" ] && [ -z "${path_python}" ]
	then
		return 0
	fi

	version_python="$("${name_python}" -c "${code_version}")"

	read -r version_major version_minor <<< "${version_python}"

	number_found=$(( version_major * 100 + version_minor ))
	number_required=$(( version_python_major * 100 + version_python_minor ))

	if [ "${number_found}" -lt "${number_required}" ]
	then
		frobulator.err "Python ${version_python_major}.${version_python_minor} or newer required" "[ ${version_major}.${version_minor} ]"

		return 1
	fi

}

ollama_install () {

	# use to install ollama when missing

	local path_ollama
	local file_installer
	local directory_temporary

	path_ollama="$(command -v "${name_ollama}")"

	if [ -n "${path_ollama}" ]
	then
		frobulator.inf "Ollama present" "[ ${path_ollama} ]"

		return 0
	fi

	if [ "${state_preview}" = "${state_true}" ]
	then
		frobulator.inf "Would install Ollama" "[ ${url_installer_ollama} ]"

		return 0
	fi

	# fetch the official installer

	frobulator.temporary directory_temporary

	frobulator.trap "${directory_temporary}"

	file_installer="${directory_temporary}/${name_installer_ollama}"

	frobulator.download "${url_installer_ollama}" "${directory_temporary}"

	frobulator.fail "Unable to fetch the Ollama installer" "[ ${url_installer_ollama} ]" || return

	# installer asks for sudo itself

	"${name_shell}" "${file_installer}"

	frobulator.fail "Ollama installation failed" "[ ${url_installer_ollama} ]" || return

	frobulator.scs "Ollama installed" "[ ${name_ollama} ]"

}

ollama_check () {

	# use to require ollama

	local path_ollama

	path_ollama="$(command -v "${name_ollama}")"

	if [ -n "${path_ollama}" ]
	then
		return 0
	fi

	# preview of a pending install

	if [ "${state_preview}" = "${state_true}" ] && [ "${state_ollama}" = "${state_true}" ]
	then
		return 0
	fi

	frobulator.err "Ollama not found - run again with --ollama" "[ ${url_ollama} ]"

	return 1

}

ollama_reachable () {

	# use to probe ollama once into state_reachable

	local text_version

	unset state_reachable

	text_version="$("${name_curl}" --silent --fail --max-time "${seconds_request}" "${url_ollama}${path_version}" 2> "${sink}")"

	if [ -n "${text_version}" ]
	then
		state_reachable="${state_true}"
	fi

}

ollama_wait () {

	# use to wait until ollama answers

	local seconds_deadline=$(( SECONDS + seconds_ollama_wait ))

	ollama_reachable

	while [ "${state_reachable}" != "${state_true}" ] && [ "${SECONDS}" -lt "${seconds_deadline}" ]
	do
		frobulator.timeout "${seconds_ollama_retry}"

		ollama_reachable

	done

}

model_check () {

	# use to find or download the default model

	local text_tags
	local text_model="\"name\":\"${name_model}\""

	if [ -z "${name_model}" ]
	then
		frobulator.err "Default model not found" "[ ${file_source_settings} ]"

		return 1
	fi

	if [ "${state_preview}" = "${state_true}" ] && [ "${state_model}" = "${state_true}" ]
	then
		frobulator.inf "Would download when missing" "[ ${name_model} ]"

		return 0
	fi

	# wait only for a download

	if [ "${state_model}" = "${state_true}" ]
	then
		ollama_wait
	else
		ollama_reachable
	fi

	if [ "${state_reachable}" != "${state_true}" ] && [ "${state_model}" = "${state_true}" ]
	then
		frobulator.err "Ollama not answering - model not downloaded" "[ ${url_ollama} ]"

		return 1

	elif [ "${state_reachable}" != "${state_true}" ]
	then
		frobulator.wrn "Ollama not answering - model not checked" "[ ${url_ollama} ]"

		return 0
	fi

	text_tags="$("${name_curl}" --silent --fail --max-time "${seconds_request}" "${url_ollama}${path_tags}" 2> "${sink}")"

	if [[ "${text_tags}" == *"${text_model}"* ]]
	then
		frobulator.inf "Model present" "[ ${name_model} ]"

		return 0
	fi

	if [ "${state_model}" != "${state_true}" ]
	then
		frobulator.wrn "Model not installed - run again with --model" "[ ${name_model} ]"

		return 0
	fi

	# download through ollama

	frobulator.background pull "[ ${name_model} ]" -- frobulator.silence log "${name_ollama} ${command_pull} ${name_model}"

	frobulator.fail "Unable to download the model" "[ ${name_model} ]" || return

	frobulator.scs "Model installed" "[ ${name_model} ]"

}

installation_sessions_check () {

	# use to refuse while ada runs

	local path_arguments
	local path_launcher
	local index_launcher
	local pid_session

	local -a list_arguments=()
	local -a list_sessions=()

	for path_arguments in /proc/[0-9]*/cmdline
	do
		if [ ! -O "${path_arguments}" ]
		then
			continue
		fi

		mapfile -d '' -t list_arguments 2> "${sink}" < "${path_arguments}"

		# launcher after a python interpreter

		index_launcher=0

		if [[ "${list_arguments[0]##*/}" == python* ]]
		then
			index_launcher=1
		fi

		path_launcher="${list_arguments[index_launcher]}"

		if [ -z "${path_launcher}" ] || [ "${path_launcher##*/}" != "${name_executable}" ]
		then
			continue
		fi

		# same file by path or link

		if [ "${path_launcher}" = "${file_executable}" ] ||
		   [ "${path_launcher}" -ef "${file_executable}" ] ||
		   [ "${path_arguments%/cmdline}/cwd/${path_launcher}" -ef "${file_executable}" ]
		then
			pid_session="${path_arguments%/cmdline}"

			list_sessions+=("${pid_session##*/}")
		fi

	done

	if [ "${#list_sessions[@]}" -gt 0 ]
	then
		frobulator.err "Close the running ADA sessions before replacing the installation" "[ PIDs ${list_sessions[*]} ]"

		return 1
	fi

}

installation_backup () {

	# use to keep the previous installation

	if [ ! -e "${file_executable}" ] && [ ! -d "${path_library}" ]
	then
		return 0
	fi

	step_run frobulator.directory "${directory_backup}" || return

	if [ -e "${file_executable}" ]
	then
		step_run frobulator.copy "${directory_binary}" "${directory_backup}" "${name_executable}" || return
	fi

	# move old library aside

	if [ -d "${path_library}" ]
	then
		step_run frobulator.move "${directory_library}" "${directory_backup}" "${name_library}" || return
	fi

	frobulator.inf "Backed up previous installation" "[ ${directory_backup} ]"

}

library_install () {

	# use to install the program

	local -a list_modules=()

	mapfile -t list_modules < <(find "${directory_source_library}" -maxdepth 1 -type f -name "${pattern_python}" -printf '%f\n')

	if [ "${#list_modules[@]}" -eq 0 ]
	then
		frobulator.err "No modules found" "[ ${directory_source_library} ]"

		return 1
	fi

	step_run frobulator.directory "${path_library}" || return

	step_run frobulator.directory "${directory_binary}" || return

	list=("${list_modules[@]}")

	step_run frobulator.copy "${directory_source_library}" "${path_library}" "${list[@]}" || return

	list=()

	step_run frobulator.copy "${directory_source}" "${directory_binary}" "${name_executable}" || return

	step_run frobulator.permissions public execute "${file_executable}" || return

	frobulator.scs "Installed" "[ ${file_executable} ]"

}

configuration_install () {

	# use to install missing settings

	local name_file
	local file_source
	local file_target
	local status_compare

	step_run frobulator.directory "${directory_configuration}" || return

	for name_file in "${list_configuration[@]}"
	do
		file_source="${directory_source_configuration}/${name_file}"
		file_target="${directory_configuration}/${name_file}"

		# missing file gets the default

		if [ ! -e "${file_target}" ]
		then
			step_run frobulator.copy "${directory_source_configuration}" "${directory_configuration}" "${name_file}" || return

			frobulator.inf "Installed default" "[ ${file_target} ]"

			continue
		fi

		cmp --silent "${file_source}" "${file_target}"

		status_compare="${?}"

		# changed file keeps the user's copy

		if [ "${status_compare}" -ne 0 ]
		then
			step_run cp -- "${file_source}" "${file_target}${extension_default}" || return

			frobulator.inf "Kept your ${name_file} - new default saved beside it" "[ ${name_file}${extension_default} ]"
		fi

	done

}

memory_install () {

	# use to start the memory index once

	step_run frobulator.directory "${directory_memory}" || return

	if [ ! -e "${file_index}" ]
	then
		step_run frobulator.copy "${directory_source_memory}" "${directory_memory}" "${name_index}" || return

		frobulator.inf "Memory index started" "[ ${file_index} ]"
	fi

}

data_secure () {

	# use to keep data private

	local directory_data

	local -a list_data=(
		"${directory_share}"
		"${directory_sessions}"
		"${directory_logs}"
		"${directory_cache}"
	)

	for directory_data in "${list_data[@]}"
	do
		step_run frobulator.directory "${directory_data}" || return

	done

	list=("${list_data[@]}")

	step_run frobulator.permissions private "${list[@]}" || return

	list=()

}

service_install () {

	# use to enable preload at login

	step_run frobulator.directory "${directory_target}" || return

	step_run frobulator.copy "${directory_source_configuration}" "${directory_service}" "${name_service}" || return

	if [ ! -L "${file_service_link}" ]
	then
		step_run ln --symbolic -- "../${name_service}" "${file_service_link}" || return
	fi

	frobulator.scs "Preload at login enabled" "[ ${file_service} ]"

}

service_reachable () {

	# use to find the user's service manager into state_service

	local path_systemctl

	unset state_service

	# real home only

	if [ -n "${ADA_INSTALL_HOME}" ]
	then
		return 0
	fi

	path_systemctl="$(command -v "${name_systemctl}")"

	if [ -z "${path_systemctl}" ]
	then
		return 0
	fi

	"${name_systemctl}" --user show-environment > "${sink}" 2>&1

	if [ "${?}" -eq 0 ]
	then
		state_service="${state_true}"
	fi

}

service_start () {

	# use to warm the model cache now

	service_reachable

	if [ "${state_service}" != "${state_true}" ]
	then
		frobulator.inf "Preload starts at next login" "[ ${name_service} ]"

		return 0
	fi

	step_run frobulator.service reload || return

	step_run "${name_systemctl}" --user start --no-block "${name_service}" || return

	frobulator.scs "Preload started" "[ ${name_service} ]"

}

service_reload () {

	# use to forget the removed service

	service_reachable

	if [ "${state_service}" != "${state_true}" ]
	then
		return 0
	fi

	step_run frobulator.service reload || return

}

manual_install () {

	# use to install the manual page

	step_run frobulator.directory "${directory_manual}" || return

	step_run frobulator.copy "${directory_source_documentation}" "${directory_manual}" "${name_manual}" || return

	frobulator.scs "Manual installed" "[ man ${name_executable} ]"

}

program_remove () {

	# use to move the program to the trash

	local path_item
	local count_removed=0

	local -a list_program=(
		"${file_service_link}"
		"${file_service}"
		"${file_executable}"
		"${file_manual}"
		"${directory_library}"
	)

	for path_item in "${list_program[@]}"
	do
		if [ -e "${path_item}" ] || [ -L "${path_item}" ]
		then
			step_run "${name_trash}" "${command_trash}" -- "${path_item}" || return

			(( count_removed ++ ))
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

	# use to move settings and data to the trash

	local path_item

	local -a list_data=(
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
	requirements_install "${list_requirements_uninstall[@]}"

	frobulator.complete halt

	installation_sessions_check

	frobulator.complete halt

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

requirements_install "${list_requirements[@]}"

frobulator.complete halt

python_check

frobulator.complete halt

if [ "${state_ollama}" = "${state_true}" ]
then
	ollama_install

	frobulator.complete halt
fi

ollama_check

frobulator.complete halt

model_check

frobulator.complete halt

installation_sessions_check

frobulator.complete halt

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
