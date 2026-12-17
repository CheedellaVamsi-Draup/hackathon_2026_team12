A data source is being added to Draup's DPD profile table. Each source column below holds
information about the person that no existing DPD column holds, so a new DPD column will be
added for it. Name that column for each one.

- source_field: the source column name, exactly as given.
- name: the new column's name, camelCase (continuingEducationFlag), letters and digits only.
- parent: the existing DPD group it belongs inside, or "" for the top level. The groups and
  their fields are below; the name must not repeat one of the group's fields.
- type: text, number, date, boolean or list (boolean for yes/no or Y/N values).
- description: one short sentence, for the engineer who adds it, on what the column holds.

<groups>
{{groups}}
</groups>
